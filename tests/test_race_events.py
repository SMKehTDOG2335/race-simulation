import configparser
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from racesim.src.check_pars import check_pars
from racesim.src.import_pars import import_pars
from racesim.src.race import Race
from racesim.src.race_handle import race_handle


class RaceEventTests(unittest.TestCase):
    def load_race(self, phases, retirements, domain="time"):
        config = configparser.ConfigParser()
        parameters = Path(__file__).resolve().parents[1] / "racesim" / "input" / "parameters"
        config.read(parameters / "pars_Shanghai_2019.ini")
        config["EVENT_PARS"]["event_pars"] = json.dumps({
            "fcy_data": {"domain": domain, "phases": phases},
            "retire_data": {"domain": domain, "retirements": retirements},
        })
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "race.ini"
            with path.open("w") as config_file:
                config.write(config_file)
            return import_pars(False, False, str(path.resolve()), "pars_mcs.ini")[0]

    def validate(self, parameters):
        check_pars({"use_print": False, "no_workers": 1, "no_sim_runs": 1, "use_vse": False}, parameters)

    def test_time_based_virtual_safety_car_runs_without_physical_safety_car_fields(self):
        parameters = self.load_race([[400.0, 600.0, "VSC", None, None]], [])
        self.validate(parameters)
        race = race_handle(parameters, use_prob_infl=False, create_rand_events=False, vse_paths=None)
        self.assertEqual(race.result_status, 0)
        self.assertIn("VSC", race.flagstates)

    def test_safety_car_fields_apply_only_to_time_based_physical_safety_car(self):
        for domain, phase in (
            ("time", [400.0, 800.0, "SC", 10.0, 3]),
            ("progress", [4.0, 6.0, "SC", None, None]),
            ("progress", [4.0, 6.0, "VSC", None, None]),
        ):
            with self.subTest(domain=domain, phase=phase):
                self.validate(self.load_race([phase], [], domain))

        for domain, phase in (
            ("time", [400.0, 800.0, "VSC", 10.0, 3]),
            ("progress", [4.0, 6.0, "SC", 10.0, 3]),
            ("time", [400.0, 800.0, "SC", None, 3]),
            ("time", [400.0, 800.0, "SC", 10.0, None]),
            ("time", [400.0, 800.0, "SC", 101.0, 3]),
            ("time", [400.0, 800.0, "SC", 10.0, 1]),
        ):
            with self.subTest(domain=domain, phase=phase):
                with self.assertRaises(RuntimeError):
                    self.validate(self.load_race([phase], [], domain))

    def test_null_disables_random_events(self):
        parameters = self.load_race(None, None)
        self.validate(parameters)
        with patch.object(Race, "create_random_events") as generate:
            race = race_handle(parameters, use_prob_infl=False, create_rand_events=True, vse_paths=None)
        generate.assert_not_called()
        self.assertEqual(race.result_status, 0)
        self.assertEqual(set(race.flagstates), {"G"})
        self.assertTrue(all(retirement is None for retirement in race.retire_data["retirements"]))

    def test_empty_lists_allow_random_events(self):
        parameters = self.load_race([], [])
        self.validate(parameters)
        generated_phases = {"domain": "time", "phases": []}
        generated_retirements = {"domain": "time", "retirements": [None] * len(parameters["driver_pars"])}
        with patch.object(Race, "create_random_events",
                          return_value=(generated_phases, generated_retirements)) as generate:
            race = race_handle(parameters, use_prob_infl=False, create_rand_events=True, vse_paths=None)
        generate.assert_called_once()
        self.assertEqual(race.result_status, 0)
