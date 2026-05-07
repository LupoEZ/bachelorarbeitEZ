import time
import math
import json
import hydra
import paho.mqtt.client as mqtt

from omegaconf import DictConfig, OmegaConf
from abc import ABC



class MQTTClient(ABC):

    def __init__(self, user, pw, host, port, qos, hostname, clean_session=True):

        self.host = host
        self.port = port
        self.hostname = hostname
        self.client_id = self.hostname + '_session'
        self.client = mqtt.Client(client_id=self.client_id, clean_session=clean_session)
        self.client.username_pw_set(user, pw)

        self.is_connected = False
        self.client.on_connect = self.on_connect
        self.client.connect(self.host, self.port, keepalive=60)

        self.qos = qos
        self.test_connection()


    def test_connection(self):
        start = time.time()
        while not self.is_connected:
            self.client.loop()
            time.sleep(0.1)
            if time.time() - start > 2:
                print('Connection to broker failed.')
                exit(1)

    def hostname_to_topic(self, hostname):
        topics = []
        if 'edison' in hostname:
            topics.append(hostname[:6])
            topics.append(hostname[6:])
        else:
            topics.append('notImplemented')
            topics.append(hostname)
        return topics


    def on_connect(self, client, userdata, flags, rc):  # The callback for when the client connects to the broker
        self.is_connected = True
        # print("Connected with result code {0}".format(str(rc)))  # Print result of connection attempt


class MQTTFetcher(MQTTClient):
    def __init__(self, user, pw, host, port, qos, hostname, clean_session):
        super().__init__(user, pw, host, port, qos, hostname, clean_session=clean_session)
        self.client.on_message = self.on_message
        self.client.on_disconnect = self.on_disconnect
        self.max_loop_time = 5

        self.measurements = []


    def on_message(self, client, userdata, msg):  # The callback for when a PUBLISH message is received from the server.
        # print("Message received-> " + msg.topic + " " + str(msg.payload, 'UTF-8'))  # Print a received msg
        self.measurements.append(json.loads(str(msg.payload, 'UTF-8')))

    def on_disconnect(self, client, userdata, rc):
        # print("disconnecting reason  "  +str(rc))
        pass


    def get_topic(self):
        return '/'.join(self.hostname_to_topic(self.hostname)+['#'])

    def subscribe(self):
        self.client.subscribe(self.get_topic(), qos=self.qos)
        # print('subscribed to topic:', self.get_topic())

    def unsubscribe(self):
        self.client.unsubscribe(self.get_topic())
        # print('unsubscribed to topic:', self.get_topic())

    def disconnect(self):
        self.client.disconnect()

    def loop(self, timeout=None):
        if timeout is None:
            timeout = self.max_loop_time + 0.1
        self.client.loop(float(timeout))

    def get_measurements(self):
        return self.measurements

    def get_max_loop_time(self):
        return self.max_loop_time



class MQTTPulbisher(MQTTClient):
    def __init__(self, user, pw, host, port, qos):
        super().__init__(user, pw, host, port, qos, 'publisher')
        #self.connect()
        self.client.loop_start()

    def publish_test(self, num_messages):
        print("TEST: sending", num_messages, "messages")
        t0 = time.time()
        for i in range(num_messages):
            self.client.publish("/testing/value1", str(math.sin(0.1*i)), qos=self.qos)
            self.client.publish("/testing/value2", str(math.cos(0.1*i)), qos=self.qos)
            time.sleep(0.001)
        print('elapsed time', time.time()-t0)
        print('values', num_messages)

    def publish_m(self, topics, m):
        self.client.publish('/'.join(topics), m, qos=self.qos)

    def begin(self):
        pass

    def take_samples(self, samples):
        # print('publish ', len(samples), 'samples')
        # new_samples = []
        for (t, pdu_dict) in samples:
            for hostname, measurements in pdu_dict.items():
                for metric, value in measurements.items():
                    row = t, hostname, metric, value
                    topics = self.hostname_to_topic(hostname)
                    m_json = {"t": t, "val": value}
                    self.publish_m(topics+[metric], json.dumps(m_json))

                    #m_json = {t: value}
                    #self.publish_m(topics+[metric], json.dumps(m_json))

    def stop(self):
        pass
