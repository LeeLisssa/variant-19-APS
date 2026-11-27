import unittest

from smo import auto_mode
from smo.config import Config, parse_rates
from smo.simulation_controller import SimulationController


class FakeRandom:
    """Выдает заранее заданные интервалы между заявками и времена обслуживания."""

    def __init__(self, intervals, services):
        self.intervals = list(intervals)
        self.services = list(services)

    def expovariate(self, rate):
        return self.intervals.pop(0)

    def uniform(self, a, b):
        return self.services.pop(0)


class ScenarioTest(unittest.TestCase):
    """Маленькая система, просчитанная вручную: 2 источника, 1 прибор, буфер на 2 места, 5 заявок.

    Заявки приходят в моменты 1 (1.1), 2 (2.1), 3 (1.2), 4 (2.2), 5 (1.3),
    обслуживание длится 10, 4 и 5.
    """

    def setUp(self):
        config = Config(sources=2, rates=1, devices=1, service_min=1, service_max=10,
                        buffer_size=2, requests=5)
        self.rng = FakeRandom([1, 2, 2, 2, 2, 100], [10, 4, 5])
        self.sim = SimulationController(config, self.rng, keep_journal=True)

    def step(self):
        self.sim.process_next_event()
        return self.sim.snapshot()

    def buffer(self, state):
        return [slot["request"] for slot in state["buffer"]]

    def test_step_by_step(self):
        s = self.step()         # 1.1 пришла в пустую систему и сразу ушла на прибор
        self.assertEqual(s["time"], 1)
        self.assertEqual(s["devices"][0]["request"], "1.1")
        self.assertEqual(s["devices"][0]["end"], 11)
        self.assertEqual(self.buffer(s), [None, None])
        self.assertEqual(s["markers"], [2])

        s = self.step()         # 2.1 встала на место 2
        self.assertEqual(self.buffer(s), [None, "2.1"])
        self.assertEqual(s["markers"], [1])

        s = self.step()         # 1.2 встала на место 1, буфер заполнен
        self.assertEqual(self.buffer(s), ["1.2", "2.1"])
        self.assertEqual(s["markers"], [2])

        s = self.step()         # 2.2 выбила заявку под указателем (2.1)
        self.assertEqual(s["time"], 4)
        self.assertEqual(self.buffer(s), ["1.2", "2.2"])
        self.assertEqual(s["markers"], [1])
        self.assertEqual(s["total"]["rejected"], 1)

        s = self.step()         # 1.3 выбила 1.2, это последняя заявка
        self.assertEqual(self.buffer(s), ["1.3", "2.2"])
        self.assertEqual(s["markers"], [2])
        self.assertTrue(s["stopped"])

        s = self.step()         # прибор освободился: первой идет заявка первого источника
        self.assertEqual(s["time"], 11)
        self.assertEqual(s["devices"][0]["request"], "1.3")
        self.assertEqual(self.buffer(s), [None, "2.2"])

        s = self.step()
        self.assertEqual(s["time"], 15)
        self.assertEqual(s["devices"][0]["request"], "2.2")

        s = self.step()
        self.assertEqual(s["time"], 20)
        self.assertTrue(s["finished"])
        self.assertFalse(self.sim.process_next_event())

    def test_statistics(self):
        self.sim.run()
        stats = self.sim.statistics
        self.assertEqual([stats.generated_count(1), stats.generated_count(2)], [3, 2])
        self.assertEqual([stats.rejected_count(1), stats.rejected_count(2)], [1, 1])
        self.assertAlmostEqual(stats.refusal_probability(1), 1 / 3)
        self.assertAlmostEqual(stats.refusal_probability(), 0.4)
        # первый источник: 1.1 ждала 0 и обслуживалась 10, 1.3 ждала 6 и обслуживалась 4
        self.assertAlmostEqual(stats.mean_waiting_time(1), 3)
        self.assertAlmostEqual(stats.waiting_time_variance(1), 18)
        self.assertAlmostEqual(stats.mean_service_time(1), 7)
        self.assertAlmostEqual(stats.mean_system_time(1), 10)
        # второй источник: 2.2 ждала 11 и обслуживалась 5
        self.assertAlmostEqual(stats.mean_waiting_time(2), 11)
        self.assertAlmostEqual(stats.mean_system_time(2), 16)
        # прибор работал 19 из 20
        self.assertAlmostEqual(stats.device_utilization(1), 0.95)
        self.assertEqual(self.rng.intervals, [])
        self.assertEqual(self.rng.services, [])


class ModelTest(unittest.TestCase):

    def test_every_request_is_served_or_rejected(self):
        configs = [
            Config(seed=1, requests=300),
            Config(seed=2, requests=300, rates=0.3, buffer_size=2),
            Config(seed=3, requests=300, rates=[0.4, 0.2, 0.1], buffer_size=6, zoned=True),
            Config(seed=4, requests=200, sources=5, rates=0.05, devices=4, buffer_size=10),
        ]
        for config in configs:
            sim = SimulationController(config)
            sim.run()
            stats = sim.statistics
            state = sim.snapshot()
            self.assertEqual(stats.generated_count(), config.requests)
            self.assertEqual(stats.completed_count() + stats.rejected_count(), config.requests)
            self.assertTrue(sim.is_finished)
            self.assertEqual(state["total"]["in_buffer"], 0)
            self.assertEqual(state["total"]["in_service"], 0)
            for j in range(1, config.devices + 1):
                self.assertTrue(0 <= stats.device_utilization(j) <= 1)

    def test_same_seed_gives_same_result(self):
        reports = []
        for _ in range(2):
            sim = SimulationController(Config(seed=42, requests=200))
            sim.run()
            reports.append(sim.statistics.build_automatic_report())
        self.assertEqual(reports[0], reports[1])

    def test_system_time_is_waiting_plus_service(self):
        sim = SimulationController(Config(seed=7, requests=500))
        sim.run()
        stats = sim.statistics
        for i in (1, 2, 3, None):
            self.assertAlmostEqual(stats.mean_system_time(i),
                                   stats.mean_waiting_time(i) + stats.mean_service_time(i))

    def test_higher_priority_source_is_rejected_less(self):
        sim = SimulationController(Config(seed=5, requests=20000))
        sim.run()
        stats = sim.statistics
        self.assertLess(stats.refusal_probability(1), stats.refusal_probability(3))
        self.assertLess(stats.mean_waiting_time(1), stats.mean_waiting_time(3))

    def test_run_until_time(self):
        sim = SimulationController(Config(seed=5, requests=100000))
        sim.run(until_time=50)
        self.assertTrue(sim.is_finished)
        self.assertLess(sim.statistics.generated_count(), 100)
        self.assertGreaterEqual(sim.current_time, 50)

    def test_steps_and_calendar(self):
        config = Config(seed=11, requests=40)
        sim = SimulationController(config, keep_journal=True)
        time = 0
        while sim.process_next_event():
            state = sim.snapshot()
            self.assertGreaterEqual(state["time"], time)
            time = state["time"]
            self.assertEqual(len(state["calendar"]), config.sources + config.devices + 1)
            self.assertTrue(state["events"])
            if not state["finished"]:
                self.assertEqual(sum(row["next"] for row in state["calendar"]), 1)


class ConfigTest(unittest.TestCase):

    def test_load(self):
        self.assertAlmostEqual(Config().load, 1.17)     # 3 * 0.12 * 6.5 / 2

    def test_rates(self):
        self.assertEqual(Config(sources=4, rates=0.2).rates, [0.2] * 4)
        self.assertEqual(parse_rates("0.08; 0.1; 0.12"), [0.08, 0.1, 0.12])
        self.assertEqual(parse_rates("0,12"), [0.12])

    def test_wrong_parameters(self):
        wrong = [
            dict(sources=0),
            dict(rates=[0.1, 0.2]),
            dict(rates=-1),
            dict(devices=0),
            dict(service_min=5, service_max=2),
            dict(buffer_size=0),
            dict(buffer_size=2, zoned=True),
            dict(requests=0),
        ]
        for params in wrong:
            with self.assertRaises(ValueError):
                Config(**params)
        with self.assertRaises(ValueError):
            parse_rates("abc")


class AutoModeTest(unittest.TestCase):

    def test_requests_needed(self):
        self.assertEqual(auto_mode.requests_needed(0.1), 2430)
        self.assertEqual(auto_mode.requests_needed(0.5), 270)

    def test_auto_run_reaches_accuracy(self):
        result = auto_mode.auto_run(Config(seed=3))
        runs = result["runs"]
        self.assertTrue(result["ok"])
        self.assertEqual(runs[0]["n"], 100)
        self.assertLess(runs[-1]["diff"], 0.1)
        self.assertEqual(result["n"], runs[-1]["n"])
        self.assertEqual(result["report"]["total"]["generated"], result["n"])

    def test_auto_run_without_rejections(self):
        result = auto_mode.auto_run(Config(seed=1, devices=10), n_max=1000)
        self.assertEqual([run["n"] for run in result["runs"]], [100, 1000])
        self.assertTrue(result["ok"])
        self.assertEqual(result["report"]["total"]["rejected"], 0)

    def test_sweep(self):
        result = auto_mode.sweep(Config(seed=1), "devices", 1, 3, 1, n_max=2000)
        rows = result["rows"]
        self.assertEqual([row["value"] for row in rows], [1, 2, 3])
        # чем больше приборов, тем меньше отказов
        self.assertGreater(rows[0]["p_refusal"], rows[1]["p_refusal"])
        self.assertGreater(rows[1]["p_refusal"], rows[2]["p_refusal"])

    def test_sweep_wrong_range(self):
        with self.assertRaises(ValueError):
            auto_mode.sweep(Config(), "devices", 3, 1, 1)
        with self.assertRaises(ValueError):
            auto_mode.sweep(Config(), "devices", 1, 2, 0.5)
        with self.assertRaises(ValueError):
            auto_mode.sweep(Config(rates=[0.1, 0.2, 0.3]), "sources", 1, 3, 1)


if __name__ == "__main__":
    unittest.main()
