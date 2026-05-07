import sys
import time
import subprocess
import swsEnergyMetering.mqttEnergy as metering

@metering.energy_metering
def work(args):
    time.sleep(10)
    java_start_epoch = time.time()
    print(f"=== java start (epoch={java_start_epoch}): {time.ctime(java_start_epoch)} ===", flush=True)

    out = subprocess.Popen(args[1:], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    stdout, stderr = out.communicate()

    java_end_epoch = time.time()
    print(f"=== java end   (epoch={java_end_epoch}): {time.ctime(java_end_epoch)} ===", flush=True)
    print(f"=== java rc: {out.returncode} ===", flush=True)

    time.sleep(10)
    meta = {
        "java_start_epoch": java_start_epoch,
        "java_end_epoch": java_end_epoch,
        "java_duration_s": java_end_epoch - java_start_epoch,
        "java_rc": out.returncode,
    }
    return stdout, stderr, meta

def wrapper(args):
    start = time.time()
    output, error, _meta = work(args)
    end = time.time()
    #if output is not None:
    #    print('BASH o:', str(output, 'UTF-8'))
    #if error is not None:
    #    print('BASH e:', str(error, 'UTF-8'))

if __name__ == "__main__":
    wrapper(sys.argv)
