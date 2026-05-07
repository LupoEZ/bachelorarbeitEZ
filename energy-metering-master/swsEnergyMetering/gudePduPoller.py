import os
import time
import json
import requests
import argparse
import hydra
from collections import deque
from omegaconf import DictConfig, OmegaConf
import pandas as pd
import urllib3
from joblib import Parallel, delayed

urllib3.disable_warnings()


class GudePDU:
    def __init__(self, host: str, ssl: bool, auth_user: str = None, auth_pw: str = None):
        self.host = host
        self.ssl = ssl
        self.auth_pw = auth_pw
        self.auth_user = auth_user

    def get_json(self):
        if self.ssl:
            url = 'https://'
        else:
            url = 'http://'

        url += self.host + '/statusjsn.js'
        # print(url)

        # Components codes found here: http://wiki.gude.info/EPC_HTTP_Interface#Status_values_from_statusjsn.js
        params = {'components': 81920}  # with sensor_descr
        # params = {'components': 16384} # without sensor_descr
        auth = self.get_auth()

        r = requests.get(url, params=params, verify=False, auth=auth, timeout=0.7)
        # print(f"{r.url}")

        if r.status_code == 200:
            return json.loads(r.text)
        else:
            raise ValueError("http request error {0}".format(r.status))

    def get_auth(self):
        auth = None
        if self.auth_user:
            auth = requests.auth.HTTPBasicAuth(self.auth_user, self.auth_pw)
        return auth

    def get_powers(self):
        t_start = time.time()
        raw_json = self.get_json()

        t = (time.time() + t_start) / 2

        sensor_descr_list = raw_json["sensor_descr"][1]["properties"]
        sensor_values_list = raw_json["sensor_values"][1]["values"]

        measurements = {}
        for descr, vals in zip(sensor_descr_list, sensor_values_list):
            hostname = descr["name"]
            volts = vals[0]['v']
            amperes = vals[1]['v']
            power_factor = vals[7]['v']
            active_power = volts * amperes * power_factor
            # active_power_pdu_rounded = vals[4]['v']
            measurements[hostname] = {"active_power_calculated": active_power}
        return t, measurements


class GudePDUPoller:
    def __init__(self, ips, samples_per_second: int, ssl: bool, saver, auth_user: str = None, auth_pw: str = None):
        self.ips = ips
        self.samples_per_second = samples_per_second
        self.cycle_time = 1. / self.samples_per_second
        self.ssl = ssl
        self.auth_user = auth_user
        self.auth_pw = auth_pw
        self.sleep_time_init = 2
        self.sleep_time = self.sleep_time_init
        self.sleep_time_max = 60

        self.saver = saver

        self.gude_pdus = {}
        for ip in ips:
            self.gude_pdus[ip] = GudePDU(ip, ssl, self.auth_user, self.auth_pw)
        self.avail_pdus = self.gude_pdus
        self.recently_failing_pdus = set()

        print('PDUPoller initialized')

    @staticmethod
    def sample_one_pdu(ip, pdu):
        sucessful = False
        # print("Getting powers from ip", ip)
        new_samples = None
        try:
            new_samples = pdu.get_powers()
            # samples.append(new_samples)
        except (ValueError, OSError) as e:
            print("No powers available from ip", ip)
            print("Original error", e)
        else:
            sucessful = True
        return ip, sucessful, new_samples

    def sample_all(self):
        samples = []

        results = Parallel(n_jobs=5, batch_size=1)(
            delayed(GudePDUPoller.sample_one_pdu)(ip, pdu) for ip, pdu in self.avail_pdus.items())

        for ip, successful, result_samples in results:
            if not successful:
                # self.avail_pdus.pop(ip)
                self.recently_failing_pdus.add(ip)
                print("Sampling all PDUS but no success for PDU with IP", ip, result_samples)
                pass
            else:
                samples.append(result_samples)
                self.recently_failing_pdus.discard(ip)

        return samples

    def sample_continuously(self, stop_after_seconds=None):
        sampling_start = time.time()
        self.saver.begin()

        time_delta = 0
        start = None

        while (stop_after_seconds is None) or time.time() - sampling_start < stop_after_seconds:

            if start != None:
                previous_cycle_time = time.time() - start
                time_delta = time_delta + (self.cycle_time - previous_cycle_time) * 0.1
                # print("time_delta", time_delta)

            start = time.time()
            # print("time", start)

            if self.recently_failing_pdus == set(self.avail_pdus.keys()):
                print()
                print("No PDUS available. Sleeping for", self.sleep_time, "s and retrying.")
                self.recently_failing_pdus = {}
                time.sleep(self.sleep_time)
                self.sleep_time = min(self.sleep_time_max, self.sleep_time * 1.44)
                print("Increasing sleep time")
            else:
                self.sleep_time = self.sleep_time_init

            all_samples = self.sample_all()
            self.saver.take_samples(all_samples)
            cycle_duration = time.time() - start
            remaining_cycle_time = self.cycle_time - cycle_duration + time_delta
            if remaining_cycle_time < 0:
                print("Warning: Cycle took", cycle_duration, "s, but should only take", self.cycle_time,
                      "s in order to sample", self.samples_per_second, "times per second")
            else:
                time.sleep(remaining_cycle_time)
        self.saver.stop()


class CSVSaver:
    def __init__(self, path):
        self.path = path
        self.cached_samples = []
        self.headers = ["time", "host", "metric", "value"]

    def begin(self):
        pass

    def take_samples(self, samples):
        # new_samples = []
        for (t, pdu_dict) in samples:
            for hostname, measurements in pdu_dict.items():
                for metric, value in measurements.items():
                    row = t, hostname, metric, value
                    self.cached_samples.append(row)

    def stop(self):
        print('path:', self.path)
        df = pd.DataFrame(self.cached_samples, columns=self.headers)
        df.to_csv(self.path)


@hydra.main(config_name='config')
def main(cfg: DictConfig):
    print('Starting Gude PDU Poller')
    print('Using the following configuration:')
    print(OmegaConf.to_yaml(cfg))

    user = cfg.pdu.user
    pw = cfg.pdu.pw
    ips = cfg.pdu.ips
    ssl = cfg.pdu.ssl
    timeout = cfg.poller.timeout
    out_dir = cfg.poller.out_dir
    samples_per_second = cfg.poller.samples_per_second

    csv_sample_store = CSVSaver(os.path.join(out_dir, "tmp.csv"))
    pdu_poller = GudePDUPoller(ips, samples_per_second, ssl, csv_sample_store, user, pw)
    pdu_poller.sample_continuously(timeout)
    # gude_pdu_1 = GudePDU("192.168.34.35", True, user, pw)
    # gude_pdu_1.get_powers()


if __name__ == '__main__':
    main()
