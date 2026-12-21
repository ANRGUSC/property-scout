import copy
import unittest
from html.parser import HTMLParser

from scout.campaign_report import render


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.ids = []
        self.hrefs = []
        self.tags = set()
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.add(tag)
        attrs = dict(attrs)
        if "id" in attrs:
            self.ids.append(attrs["id"])
        if "href" in attrs:
            self.hrefs.append(attrs["href"])


def ledger():
    return {
        "schema": "scout-campaign-result/1",
        "component": "Job queue",
        "manifest_sha256": "a" * 64,
        "engines": {"ltl": "b" * 64},
        "limits": {"product_nodes": 10},
        "cells": [
            dict(model="normal", requirement="drains", status="Verified",
                 result={"verdict": "Verified"}, exposure=0, adequacy="unexercised",
                 revision="v1", statement="Every stop drains the queue.",
                 reference="requirements.md", graph_sha256="c" * 64),
            dict(model="stalled", requirement="drains", status="Violated",
                 result={"verdict": "Violated", "trace": {
                     "start": 0, "prefix": [],
                     "cycle": [{"slot": 0, "action": "stop", "to": 0}]}}),
            dict(model="busy", requirement="drains", status="Inconclusive",
                 result={"verdict": "Inconclusive", "reason": "budget exceeded"}),
        ],
        "review_queue": [
            dict(model="stalled", requirement="drains", reason="replay-counterexample"),
            dict(model="busy", requirement="drains", reason="resolve-inconclusive"),
            dict(model="normal", requirement="drains", reason="unexercised"),
        ],
    }


class CampaignReport(unittest.TestCase):
    def test_legacy_ledger_preserves_queue_order_status_and_provenance(self):
        data = ledger()
        original = copy.deepcopy(data)
        html = render(data)
        self.assertEqual(render(data), html)
        self.assertEqual(data, original)
        parsed = Links(html)
        self.assertEqual(len(set(parsed.ids)), len(parsed.ids))
        self.assertTrue(all(link.startswith("#") and link[1:] in parsed.ids
                            for link in parsed.hrefs))
        self.assertEqual([i for i in parsed.ids if i.startswith("check-")],
                         ["check-2", "check-3", "check-1"])
        for status in ("Verified", "Violated", "Inconclusive"):
            self.assertIn(f"<b>1</b> {status}", html)
        for text in ("Trigger never reached", "budget exceeded", "stop", "slot 0",
                     "Only backend transitions", "Not recorded", "a" * 64, "b" * 64,
                     "c" * 64, "product_nodes", "Reachable hits</dt><dd>0"):
            self.assertIn(text, html)

    def test_markup_and_external_references_are_only_text(self):
        data = ledger()
        markup = '</title><img src="abc"><script>foo()</script>&'
        data["component"] = markup
        data["cells"][0].update(statement=markup, reference=markup,
                                fairness=[dict(step=markup, strong=False)])
        data["cells"][1]["result"]["trace"]["cycle"][0]["action"] = markup
        data["cells"][2]["result"]["reason"] = markup
        html = render(data)
        self.assertNotIn(markup, html)
        self.assertGreaterEqual(html.count("&lt;img src=&quot;abc&quot;&gt;"), 6)
        self.assertFalse(Links(html).tags.intersection({"img", "script", "link", "iframe"}))
        self.assertIn("default-src 'none'", html)

    def test_replayed_cycle_obligation_and_fairness(self):
        data = ledger()
        data["cells"][1].update(
            kind="ltl", trigger="stop",
            formula=["always", ["implies", "stop", ["eventually", "empty"]]],
            fairness=[dict(step="serve", strong=True)],
            trace=dict(kind="ltl", start=0, prefix=[], cycle=[
                dict(slot=0, action="stop", to=0, state_truth=["full"],
                     step_truth=["stop"], formula_holds=False, obligation_holds=False)],
                end=0, end_truth=["full"],
                fairness=[dict(step="serve", strong=True, taken=False,
                               enabled_any=False, enabled_all=False)]))
        html = render(data)
        for text in ("Obligation failed", "False", "cycle repeats from state 0",
                     "Strong on serve", "never enabled and never taken",
                     "<code>full</code>", "<code>stop</code>", "eventually"):
            self.assertIn(text, html)
        self.assertNotIn("Only backend transitions", html)

    def test_initial_recovery_trap_needs_no_transitions(self):
        data = ledger()
        cell = data["cells"][1]
        cell.update(kind="recover", formula="done", fairness=[],
                    trace=dict(kind="recover", start=7, end=7,
                               prefix=[], cycle=[], end_truth=["paused"],
                               trap_reachable_states=2))
        cell["result"] = {"verdict": "Violated", "trap_states": 3}
        html = render(data)
        for text in ("AG EF", "From state 7 no path reaches the goal", "paused",
                     "including itself · 2", "States with no path to the goal · 3"):
            self.assertIn(text, html)
        self.assertNotIn("cycle repeats", html)

    def test_coverage_and_cross_check_are_distinct_from_verdict(self):
        data = ledger()
        data["review_queue"].append(dict(model="normal", requirement="drains",
                                         reason="coverage-vacuous"))
        data["cells"][0].update(
            coverage=dict(status="vacuous", probes=[
                dict(atom="x", path=[1], replacement=True, status="sensitive"),
                dict(atom="x", path=[2], replacement=False, status="vacuous")]),
            cross_check=dict(backend="portable", status="Inconclusive",
                             reason="unsupported", engine_sha256="d" * 64))
        html = render(data)
        self.assertEqual(html.count('id="check-1"'), 1)
        self.assertEqual(html.count('href="#check-1"'), 3)
        for text in ("Trigger never reached", "Inspect vacuous occurrences",
                     "<b>1</b> Verified", "portable · Inconclusive · unsupported",
                     "Occurrence coverage · vacuous", "<code>[1]</code>", "sensitive",
                     "<code>[2]</code>", "false", "d" * 64):
            self.assertIn(text, html)

    def test_rejects_ambiguous_or_unusable_ledgers(self):
        for change in (
            lambda data: data.update(schema="unknown"),
            lambda data: data.update(cells=[]),
            lambda data: data["cells"].append(data["cells"][0]),
            lambda data: data["cells"][0].update(status="Violated"),
            lambda data: data["review_queue"][0].update(model="absent"),
        ):
            data = ledger()
            change(data)
            with self.assertRaises(ValueError):
                render(data)
