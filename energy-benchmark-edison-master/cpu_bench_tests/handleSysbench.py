#!/usr/bin/env python3
import typing as tp
import statistics as stat
import matplotlib.pyplot as plt
import numpy as np

from pathlib import Path


class Latencies:
    def __init__(self, l_min, l_avg, l_max, l_95th, l_sum):
        self.__l_min = l_min
        self.__l_avg = l_avg
        self.__l_max = l_max
        self.__l_95th = l_95th
        self.__l_sum = l_sum

    @property
    def l_min(self) -> float:
        return self.__l_min

    @property
    def l_avg(self) -> float:
        return self.__l_avg

    @property
    def l_max(self) -> float:
        return self.__l_max

    @property
    def l_95th(self) -> float:
        return self.__l_95th

    @property
    def l_sum(self) -> float:
        return self.__l_sum

    def __str__(self) -> str:
        return f"""
  min:              {self.l_min}
  avg:              {self.l_avg}
  max:              {self.l_max}
  95th percentile:  {self.l_95th}
  sum:              {self.l_sum}"""


class SysbenchData:
    def __init__(self, events_per_sec: float, latencies: Latencies,
                 avg_events_per_sec: float,
                 stddev_events_per_sec: float) -> None:
        self.__events_per_sec = events_per_sec
        self.__avg_events_per_sec = avg_events_per_sec
        self.__stddev_events_per_sec = stddev_events_per_sec
        self.__latencies = latencies

    @property
    def total_events_per_sec(self) -> float:
        return self.__events_per_sec

    @property
    def avg_events_per_sec(self) -> float:
        return self.__avg_events_per_sec

    @property
    def stddev_events_per_sec(self) -> float:
        return self.__stddev_events_per_sec

    @property
    def latencies(self) -> Latencies:
        return self.__latencies

    def __str__(self) -> str:
        output_str = f"""-----
Events per second:      {self.total_events_per_sec}
Avg events p/s:         {self.avg_events_per_sec}
Stddev events p/s:      {self.stddev_events_per_sec}

Latencie:{self.latencies}
-----
"""
        return output_str


def load_sysbench_output(file_path: Path) -> SysbenchData:
    total_events_per_sec = 0.0
    l_min = 0.0
    l_avg = 0.0
    l_max = 0.0
    l_95th = 0.0
    l_sum = 0.0
    avg_events_per_sec = 0.0
    stddev_events_per_sec = 0.0

    with open(file_path, "r") as sysbench_file:
        for line in sysbench_file.readlines():
            line = line.strip()
            if line.startswith("events per second"):
                total_events_per_sec = float(line.split(':')[1])
                continue

            if line.startswith("min"):
                l_min = float(line.split(":")[1])

            if line.startswith("avg"):
                l_avg = float(line.split(":")[1])

            if line.startswith("max"):
                l_max = float(line.split(":")[1])

            if line.startswith("95th"):
                l_95th = float(line.split(":")[1])

            if line.startswith("sum"):
                l_sum = float(line.split(":")[1])

            if line.startswith("events (avg/stddev)"):
                times = line.split(":")[1].split("/")
                avg_events_per_sec = float(times[0])
                stddev_events_per_sec = float(times[1])

    return SysbenchData(total_events_per_sec,
                        Latencies(l_min, l_avg, l_max, l_95th, l_sum),
                        avg_events_per_sec, stddev_events_per_sec)


class MachineEval:
    def __init__(self, machine_id: int, machine_name):
        self.__machine_id = machine_id
        self.__runs: tp.List[SysbenchData] = []
        self.__machine_name = machine_name

    @property
    def machine_id(self) -> int:
        return self.__machine_id

    @property
    def name(self) -> str:
        return self.__machine_name

    @property
    def runs(self) -> tp.List[SysbenchData]:
        return self.__runs

    def empty(self) -> bool:
        return len(self.runs) == 0

    def add_run(self, run: SysbenchData) -> None:
        self.__runs.append(run)

    def std_stddevs(self) -> float:
        stddev_values = list(map(lambda x: x.stddev_events_per_sec, self.runs))
        return stat.stdev(stddev_values)

    def calc_max_avg_events(self) -> float:
        return max(map(lambda x: x.avg_events_per_sec, self.runs))

    def print_stats(self) -> None:
        avg_values = list(map(lambda x: x.avg_events_per_sec, self.runs))
        stddev_values = list(map(lambda x: x.stddev_events_per_sec, self.runs))
        print(f"""
              {avg_values}
              {stddev_values}
              Events p/thread (avg/stddev):    ({stat.mean(avg_values):.3f}/{stat.stdev(stddev_values):.3f})
""")

    def plot_stddev(self) -> None:
        stddev_values = list(map(lambda x: x.stddev_events_per_sec, self.runs))
        plt.plot(range(1,
                       len(stddev_values) + 1),
                 stddev_values,
                 color='green',
                 linestyle=':',
                 marker='o')
        plt.ylim(0, max(stddev_values) * 1.2)
        plt.show()

    def plot_events_per_sec(self, axes, color, offset=0) -> None:
        avg_values = list(map(lambda x: x.avg_events_per_sec, self.runs))
        stddev_values = list(map(lambda x: x.stddev_events_per_sec, self.runs))
        idx_range = list(
            map(lambda x: x + offset, range(1,
                                            len(avg_values) + 1)))
        axes.errorbar(idx_range,
                      avg_values,
                      yerr=stddev_values,
                      capsize=1.5,
                      color=color,
                      linestyle=':',
                      linewidth=0.6,
                      elinewidth=0.5,
                      marker=',')

        plt.ylim(0, max(avg_values) * 1.2)


class Benchmark:
    def __init__(self):
        self.__machines: tp.Dict[int, MachineEval] = {}

    def register_machine(self, machine_eval: MachineEval) -> None:
        self.__machines[machine_eval.machine_id] = machine_eval

    def get_machine(self, machine_id) -> MachineEval:
        return self.__machines[machine_id]

    def plot_events_per_sec(self) -> None:
        colors = plt.cm.get_cmap('tab20')(np.linspace(0, 1,
                                                      len(self.__machines)))

        fig, axes = plt.subplots()
        max_runs = 0
        max_y = 0.0
        legend_values: tp.List[str] = []
        for machine_id, machine in self.__machines.items():
            if machine.empty():
                continue

            offset = (machine_id + 1) / (len(self.__machines) * 1.2) - 0.5
            max_runs = max(max_runs, len(machine.runs))
            max_y = max(max_y, machine.calc_max_avg_events())
            machine.plot_events_per_sec(axes, colors[machine_id], offset)
            legend_values.append(
                f"{machine.name}  ({machine.std_stddevs():.2f})")

        axes.get_xaxis().set_ticks(range(1, max_runs + 1))
        axes.set_ylim(0, max_y * 1.5)

        axes.legend(legend_values,
                    title="Machine  (meta stddev)",
                    fontsize='xx-small')

        for x in range(1, max_runs + 1):
            axes.axvline(x - 0.5, color='grey', linewidth=0.5)
            axes.axvline(x + 0.5, color='grey', linewidth=0.5)

        plt.show()
        #fig.savefig('machine_eval.png', dpi=1200)


def main():
    machine_name = "kine"
    num_machines = 20
    max_runs = 41

    benchmark = Benchmark()
    machine_ids = range(0, num_machines + 1)
    run_ids = range(1, max_runs)
    for machine_id in machine_ids:
        machine_eval = MachineEval(machine_id,
                                   f"{machine_name}-{machine_id:02}")
        benchmark.register_machine(machine_eval)
        for run_id in run_ids:
            data_file = Path(f"{machine_name}{machine_id:02}-{run_id:02}.yaml")
            if data_file.exists():
                parsed_data = load_sysbench_output(data_file)
                machine_eval.add_run(parsed_data)
    benchmark.plot_events_per_sec()


if __name__ == "__main__":
    main()
