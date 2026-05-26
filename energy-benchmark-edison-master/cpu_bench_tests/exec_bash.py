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
    if output is not None:
        try:
            sys.stdout.write('BASH o: ' + output.decode('utf-8', errors='replace'))
        except Exception:
            sys.stdout.write('BASH o: <unprintable stdout>\n')
        sys.stdout.flush()
    if error is not None:
        try:
            sys.stderr.write('BASH e: ' + error.decode('utf-8', errors='replace'))
        except Exception:
            sys.stderr.write('BASH e: <unprintable stderr>\n')
        sys.stderr.flush()

    # Propagate the Java process exit code so Slurm marks failed runs as failed.
    rc = 0
    if isinstance(_meta, dict):
        rc = int(_meta.get("java_rc", 0) or 0)
    sys.exit(rc)

if __name__ == "__main__":
    wrapper(sys.argv)
