from swsEnergyMetering.mqttClients import MQTTFetcher
import hydra
import time
import socket
import functools
import psutil
import os
import json
import pandas as pd
from omegaconf import DictConfig, OmegaConf



def get_username():
    return psutil.Process().username()


def init_MQTTClient(cfg, hostname, clean_session):
    user    = cfg.broker.user
    pw      = cfg.broker.pw
    host    = cfg.broker.host
    port    = cfg.broker.port
    qos     = cfg.publishing.qos
    return MQTTFetcher(user, pw, host, port, qos, hostname, clean_session)


def initialize_persistent(cfg, hostname):
    # clear connection
    mqtt_client = init_MQTTClient(cfg, hostname, True)
    mqtt_client.disconnect()
    # connect persistent
    mqtt_client = init_MQTTClient(cfg, hostname, False)
    mqtt_client.subscribe()
    # Ensure the SUBSCRIBE packet is processed before disconnecting.
    # Without a short network loop here, the broker may never register the
    # subscription, and no messages will be queued during the benchmark run.
    for _ in range(10):
        mqtt_client.loop(timeout=0.2)
        time.sleep(0.05)
    mqtt_client.disconnect()


def reconnect_persistent(cfg, hostname, exp_time, expected_end_epoch=None):
    # reconnect
    mqtt_client = init_MQTTClient(cfg, hostname, False)
    mqtt_client.subscribe()

    measurements = fetch_all_measurements(mqtt_client, exp_time, expected_end_epoch=expected_end_epoch)
    mqtt_client.unsubscribe()
    mqtt_client.disconnect()

    # clear mqtt session
    clear_client = init_MQTTClient(cfg, hostname, True)
    clear_client.disconnect()
    return measurements


def fetch_all_measurements(mqtt_client, exp_time, expected_end_epoch=None):
    start_time = time.time()
    last_change_time = start_time
    last_count = -1
    last_measurement_ts = None

    # Drain messages from the broker after reconnect.
    # We stop early if no new messages arrive for a short grace period, and we
    # always enforce a hard cap so batch jobs cannot hang indefinitely.
    try:
        exp_time_s = max(0.0, float(exp_time))
    except (TypeError, ValueError):
        exp_time_s = 0.0

    base_loop_time = float(mqtt_client.get_max_loop_time())
    # The broker will usually deliver queued messages faster than real-time,
    # so we do NOT want to wait exp_time_s in wall-clock time.
    max_total_time = max(10.0, base_loop_time, min(exp_time_s + 5.0, 60.0))
    max_total_time = min(max_total_time, 120.0)  # safety cap
    min_total_time = min(10.0, max_total_time)
    idle_grace_seconds = 2.5

    while True:
        mqtt_client.loop(timeout=0.2)

        # Track last measurement timestamp (if available)
        measurements = mqtt_client.get_measurements()
        if measurements:
            try:
                last_measurement_ts = float(measurements[-1].get("t"))
            except (TypeError, ValueError, AttributeError):
                pass

        current_count = len(mqtt_client.get_measurements())
        if current_count != last_count:
            last_count = current_count
            last_change_time = time.time()

        now = time.time()
        elapsed = now - start_time

        # Hard stop: as soon as we see the first measurement strictly after the
        # expected end epoch (wrapper_end_epoch), stop draining to avoid extra
        # live tail.
        if expected_end_epoch is not None and last_measurement_ts is not None:
            try:
                expected_end_epoch_s = float(expected_end_epoch)
            except (TypeError, ValueError):
                expected_end_epoch_s = None
            if expected_end_epoch_s is not None and last_measurement_ts > expected_end_epoch_s:
                break

        if elapsed >= max_total_time:
            break
        if elapsed >= min_total_time and (now - last_change_time) >= idle_grace_seconds:
            break

    return mqtt_client.get_measurements()


def save_measurements(data, path, *args, **kwargs):
    configuration_file = 'parameter.txt'
    measurement_file = 'energy_measurements.csv'
    path = os.path.join(*path)
    os.makedirs(path, exist_ok=True)

    metering_meta = kwargs.pop("__metering_meta", None)

    with open(os.path.join(path, configuration_file), "w") as f:
        f.write('args:' + str(args) + '\n')
        f.write('kwargs:' + str(kwargs) + '\n')
        if metering_meta is not None:
            f.write('meta_json:' + json.dumps(metering_meta, sort_keys=True) + '\n')

    df = pd.DataFrame(data)
    df.to_csv(os.path.join(path, measurement_file))


# decorator
def energy_metering(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        cfg = OmegaConf.load('/home/'+ get_username() + '/configs/config.yaml')
        hostname = socket.gethostname()

        mqtt_client = initialize_persistent(cfg, hostname)
        start_time = time.time()
        func_out = func(*args, **kwargs)
        end_time = time.time()
        exp_time = end_time-start_time

        fetch_start_time = time.time()
        measurements = reconnect_persistent(cfg, hostname, exp_time, expected_end_epoch=end_time)
        fetch_end_time = time.time()

        func_meta = None
        if isinstance(func_out, tuple) and len(func_out) > 0 and isinstance(func_out[-1], dict):
            func_meta = func_out[-1]

        metering_meta = {
            "hostname": hostname,
            "wrapper_start_epoch": start_time,
            "wrapper_end_epoch": end_time,
            "exp_time_s": exp_time,
            "fetch_start_epoch": fetch_start_time,
            "fetch_end_epoch": fetch_end_time,
            "fetch_duration_s": fetch_end_time - fetch_start_time,
            "func_meta": func_meta,
        }

        #handle measurements
        output_path = ['/tmp', get_username(), 'energy', str(start_time)]
        save_measurements(measurements, output_path, *args, **kwargs, __metering_meta=metering_meta)

        return func_out
    return wrapper


def heavy_work():
    time.sleep(5)


@hydra.main(config_name='config')
def main(cfg: DictConfig):
    print('Starting MQTT Fetcher')
    hostname = 'edison01'

    print(socket.gethostname())
    mqtt_client = initialize_persistent(cfg, hostname)

    print('Start work')
    start_time = time.time()
    heavy_work()
    end_time = time.time()
    exp_time = end_time-start_time
    print('Init new client')

    measurements = reconnect_persistent(cfg, hostname, exp_time)
    #print('results path:')
    #output_path = ['tmp', get_username(), hostname, start_time]
    #print(output_path)
    print(measurements)

if __name__ == '__main__':
    main()
