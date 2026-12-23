"""Offline model ranking with synthetic candidates."""

import unittest
from dataclasses import FrozenInstanceError, replace

from continuum_code.models.model_rank import Candidate, choose
from continuum_code.models.providers import Model


class ModelRanking(unittest.TestCase):
    def setUp(self):
        self.local = Candidate(Model("LM Studio", "basic"), 16384, latency=0.01)
        self.node = Candidate(Model("node:lab", "large"), 16384, latency=1, cost=2)

    def test_frozen(self):
        with self.assertRaises(FrozenInstanceError):
            self.local.available = False

    def test_filter_before_preference(self):
        for item in (
            replace(self.local, available=False),
            replace(self.local, capacity=9),
        ):
            self.assertIs(
                choose([item, self.node], "hello", 10, "auto", item.model), self.node
            )
        self.assertIs(choose([self.node], "", 16384, "auto"), self.node)

    def test_no_eligible_or_invalid_policy(self):
        for items, required, mode in (
            ([], 1, "auto"),
            ([self.node], 1, "local-only"),
            ([self.local], 16385, "economy"),
            ([self.local], -1, "auto"),
            ([self.local], 1, "manual"),
        ):
            with self.assertRaises(ValueError):
                choose(items, "", required, mode)

    def test_local_only_excludes_nodes_and_cloud(self):
        for provider in ("LM Studio", "Ollama"):
            item = Candidate(Model(provider), 1000)
            for other in ("node:lab", "OpenAI"):
                external = replace(self.node, model=Model(other), tools=True)
                self.assertIs(
                    choose(
                        [external, item], "run tests", 100, "local-only", external.model
                    ),
                    item,
                )

    def test_reasoning_for_complex_requests(self):
        expert = replace(self.node, reasoning=True)
        for text, size in (
            ("Analiza la arquitectura", 100),
            ("Debug this", 100),
            ("x" * 1000, 500),
            ("hi", 9000),
        ):
            self.assertIs(
                choose([expert, self.local], text, size, "auto", self.local.model),
                expert,
            )
        self.assertIs(choose([expert, self.local], "hola", 100, "auto"), self.local)

    def test_tools_in_both_languages(self):
        agent = replace(self.node, tools=True)
        for text in ("Edit the file", "Ejecuta las pruebas"):
            self.assertIs(choose([agent, self.local], text, 100, "auto"), agent)

    def test_economy_prefers_known_lowest_cost(self):
        for provider in ("LM Studio", "Ollama"):
            item = Candidate(Model(provider), 1000)
            expensive = replace(self.node, reasoning=True, tools=True)
            self.assertIs(
                choose(
                    [expensive, item], "debug tests", 100, "economy", expensive.model
                ),
                item,
            )
        for cost in (3, None, -1, float("nan")):
            other = replace(
                self.node, model=Model("node:a", "fast"), latency=0, cost=cost
            )
            self.assertIs(choose([other, self.node], "", 100, "economy"), self.node)

    def test_each_secondary_signal_and_preference(self):
        other = replace(self.node, model=Model("node:a", "a"))
        for better in (
            replace(self.node, latency=0.1),
            replace(self.node, cost=0.1),
            replace(self.node, ram=8192),
            replace(self.node, capacity=32768),
        ):
            self.assertIs(choose([other, better], "", 100, "auto"), better)
        self.assertIs(
            choose([other, self.node], "", 100, "auto", self.node.model), self.node
        )

    def test_unknown_latency_is_not_instant(self):
        for latency in (None, -1, float("nan")):
            other = replace(self.node, model=Model("node:a", "a"), latency=latency)
            self.assertIs(choose([other, self.node], "", 100, "auto"), self.node)

    def test_catalog_order_does_not_break_ties(self):
        other = replace(self.local, model=Model("Ollama", "a"))
        for items in ([self.local, other], [other, self.local]):
            self.assertIs(choose(iter(items), "hello", 10, "auto"), self.local)
