from __future__ import annotations

import unittest

from collect_trend_data import (
    _fib_data_quality,
    _market_phase_data,
    _premium_discount_location,
)


class MarketPhaseCollectorTest(unittest.TestCase):
    def source(
        self,
        source_id: str,
        timeframe: str,
        direction: str,
        hierarchy: str,
        start: float,
        target: float,
        reaction_status: str = "unreacted",
    ) -> dict:
        return {
            "source_id": source_id,
            "timeframe": timeframe,
            "direction": direction,
            "hierarchy": hierarchy,
            "anchors": {
                "S": {"price": start, "index": 1},
                "T": {"price": target, "index": 2},
            },
            "reference_levels": {
                "optimal_trade_entry_and_deep_zone_failure_0_826": (
                    target + 0.826 * (start - target)
                ),
                "structural_invalidation_S": start,
                "continuation_confirmation_T": target,
            },
            "lifecycle": {
                "zone_status": "tested",
                "causal_reaction": {"status": reaction_status},
            },
        }

    def dataset(self, timeframe: str, source: dict) -> dict:
        direction = source["direction"]
        return {
            "timeframe": timeframe,
            "detected_structure": {"trend": direction},
            "active_map": {
                "structure_layers": {
                    direction: {
                        "tactical": {"primary": source},
                        "structural": {"primary": source},
                        "macro": {"primary": source},
                    }
                }
            },
        }

    def test_premium_discount_is_direction_aware(self) -> None:
        bullish = self.source("weekly-bull", "1W", "bullish", "primary", 20, 100)
        bearish = self.source("weekly-bear", "1W", "bearish", "primary", 100, 20)

        self.assertEqual(
            _premium_discount_location(bullish, 60)["label"],
            "discount",
        )
        self.assertEqual(
            _premium_discount_location(bearish, 60)["label"],
            "premium",
        )
        self.assertEqual(
            _premium_discount_location(bullish, 110)["label"],
            "above-T-expansion",
        )

    def test_weekly_role_data_quality_accepts_independent_confirmation_layers(self) -> None:
        macro = self.source("macro", "1W", "bullish", "macro", 20, 100)
        macro["structure_scope"] = "macro"
        macro["structure_status"] = "active"
        trend = self.source("trend", "1W", "bullish", "primary", 40, 100)
        trend.update(
            {
                "structure_scope": "trend",
                "structure_status": "active",
                "anchor_method": "weekly-two-left-two-right-wick-fractal",
                "role_confirmation": {"left_bars": 2, "right_bars": 2},
            }
        )
        internal = self.source("internal", "1W", "bullish", "tactical", 60, 90)
        internal.update(
            {
                "structure_scope": "internal",
                "structure_status": "active",
                "anchor_method": "weekly-close-confirmed-wick-extremes",
                "validation": {"left_bars": 1, "right_bars": 1},
            }
        )
        active_map = {
            "analysis_hierarchy": {
                "weekly_structure_ancestry": {
                    "bullish": {
                        "macro": macro,
                        "trend": trend,
                        "internal": internal,
                    },
                    "bearish": {"macro": None, "trend": None, "internal": None},
                }
            }
        }

        self.assertEqual(
            _fib_data_quality(active_map),
            {"passed": True, "issues": []},
        )

    def test_weekly_role_data_quality_rejects_strict_record_as_internal(self) -> None:
        internal = self.source("internal", "1W", "bullish", "tactical", 60, 90)
        internal.update(
            {
                "structure_scope": "internal",
                "structure_status": "active",
            }
        )
        active_map = {
            "analysis_hierarchy": {
                "weekly_structure_ancestry": {
                    "bullish": {
                        "macro": None,
                        "trend": None,
                        "internal": internal,
                    },
                    "bearish": {"macro": None, "trend": None, "internal": None},
                }
            }
        }

        quality = _fib_data_quality(active_map)

        self.assertFalse(quality["passed"])
        self.assertEqual(
            quality["issues"],
            [
                "bullish-internal-method-mismatch",
                "bullish-internal-missing-validation",
            ],
        )

    def test_market_phase_uses_external_weekly_cycle_and_parallel_internal_move(self) -> None:
        daily = self.source("daily", "1D", "bullish", "tactical", 50, 80)
        weekly_external = self.source(
            "weekly-external", "1W", "bullish", "primary", 20, 100, "defended"
        )
        weekly_internal = self.source(
            "weekly-internal", "1W", "bearish", "tactical", 100, 50
        )
        monthly = self.source("monthly", "1M", "bullish", "macro", 10, 120)
        fib_data = [
            self.dataset("1D", daily),
            self.dataset("1W", weekly_external),
            self.dataset("1M", monthly),
        ]
        weekly_internal["anchors"]["T"]["index"] = 3
        for source in (daily, weekly_external, weekly_internal):
            source["signal"] = {"label": "NO_ACTIVE_TRIGGER"}
            source["distance_from_price"] = 1.0
        fib_active_map = {
            "analysis_hierarchy": {
                "weekly_structure_ancestry": {
                    "bullish": {
                        "macro": weekly_external,
                        "trend": None,
                        "internal": None,
                    },
                    "bearish": {
                        "macro": None,
                        "trend": None,
                        "internal": weekly_internal,
                    },
                },
                "weekly_external": {
                    "bullish": weekly_external,
                    "bearish": None,
                },
                "weekly_internal": {
                    "bullish": None,
                    "bearish": weekly_internal,
                },
                "daily_tactical": {"bullish": daily, "bearish": None},
                "monthly_context": {
                    "detected_trend": "bullish",
                    "fib_zones_actionable_by_default": False,
                },
            },
            "structure_surface": {
                "recently_defended_supports": [weekly_external],
                "recently_rejected_resistances": [],
            },
            "conflicts": [],
            "extension_state": [],
            "sources": [daily, weekly_external, weekly_internal],
            "decision_surface": {
                "nearest_support": None,
                "nearest_resistance": None,
            },
        }

        phase = _market_phase_data(
            fib_data,
            fib_active_map,
            current_price=60,
        )

        self.assertEqual(phase["secular_context_1M"], "bullish-secular-context")
        self.assertEqual(phase["primary_regime_1W"], "bullish-cycle")
        self.assertEqual(phase["tactical_phase_1D"], "bullish-tactical")
        self.assertEqual(phase["cycle_stage"], "bullish-cycle-correction")
        self.assertEqual(
            phase["hierarchy_directions"]["weekly_macro"], "bullish"
        )
        self.assertEqual(
            phase["hierarchy_directions"]["weekly_internal"], "bearish"
        )
        self.assertEqual(
            phase["weekly_ancestry_directions"],
            {"macro": ["bullish"], "trend": [], "internal": ["bearish"]},
        )
        self.assertEqual(phase["depth_or_location"], "rebounded-from-confirmed-support")
        self.assertEqual(
            phase["weekly_external_premium_discount"]["label"], "discount"
        )
        self.assertEqual(
            phase["invalidations"]["weekly_external"]["structural_invalidation_S"],
            20,
        )
        self.assertEqual(
            phase["invalidations"]["weekly_internal"]["structural_invalidation_S"],
            100,
        )

    def test_market_phase_exposes_strict_and_newer_nested_weekly_directions(self) -> None:
        daily = self.source("daily", "1D", "bullish", "tactical", 50, 80)
        weekly_external = self.source(
            "weekly-external", "1W", "bullish", "primary", 20, 100
        )
        weekly_strict = self.source(
            "weekly-strict", "1W", "bearish", "tactical", 100, 50
        )
        weekly_nested = self.source(
            "weekly-nested", "1W", "bullish", "tactical", 60, 90
        )
        weekly_nested["anchors"]["T"]["index"] = 4
        monthly = self.source("monthly", "1M", "bullish", "macro", 10, 120)
        for source in (
            daily,
            weekly_external,
            weekly_strict,
            weekly_nested,
        ):
            source["signal"] = {"label": "NO_ACTIVE_TRIGGER"}
            source["distance_from_price"] = 1.0
        fib_active_map = {
            "analysis_hierarchy": {
                "weekly_external": {
                    "bullish": weekly_external,
                    "bearish": None,
                },
                "weekly_internal": {
                    "bullish": None,
                    "bearish": weekly_strict,
                    "nested": {
                        "bullish": [weekly_nested],
                        "bearish": [],
                    },
                },
                "daily_tactical": {"bullish": daily, "bearish": None},
                "monthly_context": {
                    "detected_trend": "bullish",
                    "fib_zones_actionable_by_default": False,
                },
            },
            "structure_surface": {
                "recently_defended_supports": [],
                "recently_rejected_resistances": [],
            },
            "conflicts": [],
            "extension_state": [],
            "sources": [daily, weekly_external, weekly_strict, weekly_nested],
            "decision_surface": {
                "nearest_support": None,
                "nearest_resistance": None,
            },
        }
        phase = _market_phase_data(
            [
                self.dataset("1D", daily),
                self.dataset("1W", weekly_external),
                self.dataset("1M", monthly),
            ],
            fib_active_map,
            current_price=70,
        )

        self.assertEqual(phase["cycle_stage"], "bullish-cycle-expansion")
        self.assertEqual(
            phase["hierarchy_directions"]["weekly_internal_strict"],
            "bearish",
        )
        self.assertEqual(
            phase["hierarchy_directions"]["weekly_internal_nested"],
            "bullish",
        )
        self.assertEqual(
            phase["invalidations"]["weekly_internal_nested"][
                "structural_invalidation_S"
            ],
            60,
        )

    def test_newer_confirmed_daily_structure_overrides_stale_extension(self) -> None:
        daily = self.source("daily-bear", "1D", "bearish", "tactical", 100, 70)
        daily["anchors"]["T"]["timestamp"] = "2026-08-26"
        daily["anchors"]["T"]["confirmed_at"] = "2026-08-31"
        weekly_external = self.source(
            "weekly-external", "1W", "bullish", "primary", 20, 120
        )
        weekly_internal = self.source(
            "weekly-internal", "1W", "bearish", "tactical", 120, 70
        )
        monthly = self.source("monthly", "1M", "bullish", "macro", 10, 130)
        for source in (daily, weekly_external, weekly_internal):
            source["signal"] = {"label": "NO_ACTIVE_TRIGGER"}
            source["distance_from_price"] = 1.0
        fib_active_map = {
            "analysis_hierarchy": {
                "weekly_external": {"bullish": weekly_external, "bearish": None},
                "weekly_internal": {
                    "bullish": None,
                    "bearish": weekly_internal,
                    "nested": {"bullish": [], "bearish": []},
                },
                "daily_tactical": {"bullish": None, "bearish": daily},
            },
            "structure_surface": {
                "recently_defended_supports": [],
                "recently_rejected_resistances": [],
            },
            "conflicts": [],
            "extension_state": [
                {
                    "timeframe": "1D",
                    "direction": "bullish",
                    "confirmed_endpoint_broken_at": "2026-05-08",
                }
            ],
            "sources": [daily, weekly_external, weekly_internal],
            "decision_surface": {
                "nearest_support": None,
                "nearest_resistance": None,
            },
        }

        phase = _market_phase_data(
            [
                self.dataset("1D", daily),
                self.dataset("1W", weekly_external),
                self.dataset("1M", monthly),
            ],
            fib_active_map,
            current_price=80,
        )

        self.assertEqual(phase["tactical_phase_1D"], "bearish-tactical")
        self.assertEqual(
            phase["hierarchy_directions"]["daily_tactical"],
            "bearish",
        )
        self.assertEqual(
            phase["invalidations"]["daily_tactical"][
                "structural_invalidation_S"
            ],
            100,
        )


if __name__ == "__main__":
    unittest.main()
