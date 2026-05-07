from mqttClients import MQTTPulbisher
from gudePduPoller import GudePDUPoller
import hydra
from omegaconf import DictConfig, OmegaConf


def init_MQTTPublisher(cfg):
    user    = cfg.broker.user
    pw      = cfg.broker.pw
    host    = cfg.broker.host
    port    = cfg.broker.port
    qos     = cfg.publishing.qos
    return MQTTPulbisher(user, pw, host, port, qos)

def init_PDUPoller(cfg, mqtt_client):
    user    = cfg.pdu.user
    pw      = cfg.pdu.pw
    ips     = cfg.pdu.ips
    ssl     = cfg.pdu.ssl
    samples_per_second = cfg.poller.samples_per_second
    return GudePDUPoller(ips, samples_per_second, ssl, mqtt_client, user, pw)


@hydra.main(config_name='config')
def main(cfg: DictConfig):
    print('Starting MQTT Controller')
    #print(OmegaConf.to_yaml(cfg))

    mqtt_client = init_MQTTPublisher(cfg)
    pdu_poller = init_PDUPoller(cfg, mqtt_client)
    pdu_poller.sample_continuously()


if __name__ == '__main__':
    main()
