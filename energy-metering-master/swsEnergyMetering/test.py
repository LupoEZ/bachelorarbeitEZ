import time
import mqttEnergy


def do_work1(iterations):
    do_work(iterations)

@mqttEnergy.energy_metering
def do_work2(iterations):
    do_work(iterations)


def do_work(iterations):
    sum = 0
    for _ in range(iterations):
        for i in range(100000):
            sum += i*i

def main():

    start = time.time()
    do_work1(100)
    duration1 = time.time() - start
    print('Duration 1:', duration1)

    start = time.time()
    do_work2(100)
    duration2 = time.time() - start
    print('Duration 2:', duration2)


if __name__ == '__main__':
    main()
