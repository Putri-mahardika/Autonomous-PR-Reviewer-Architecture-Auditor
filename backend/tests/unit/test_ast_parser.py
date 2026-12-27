from app.analyzer.ast_parser import find_touched_symbols, parse_js_ts_ast
from app.analyzer.dependency_analyzer import build_import_candidate_paths, resolve_related_files

SAMPLE_TS = """import { PaymentService } from "./PaymentService";
import type { Payment } from "../models/Payment";
import express from "express";

export class PaymentController {
  async processPayment(paymentId: string) {
    return this.paymentService.process(paymentId);
  }
}

export const formatAmount = (amount: number): string => {
  return amount.toFixed(2);
};
"""


def test_parse_js_ts_ast_extracts_imports_classes_and_functions() -> None:
    summary = parse_js_ts_ast("src/controllers/PaymentController.ts", SAMPLE_TS)

    assert summary.language == "typescript"
    assert [imp.source for imp in summary.imports] == [
        "./PaymentService",
        "../models/Payment",
        "express",
    ]
    assert "PaymentService" in summary.imports[0].specifiers

    assert len(summary.classes) == 1
    assert summary.classes[0].name == "PaymentController"
    assert summary.classes[0].methods[0].name == "processPayment"
    assert summary.classes[0].methods[0].is_async is True
    assert summary.classes[0].methods[0].parameters == ["paymentId: string"]

    fn_names = [fn.name for fn in summary.functions]
    assert "processPayment" in fn_names
    assert "formatAmount" in fn_names


def test_find_touched_symbols_identifies_changed_method() -> None:
    summary = parse_js_ts_ast("src/controllers/PaymentController.ts", SAMPLE_TS)
    touched = find_touched_symbols(summary, {7})

    assert len(touched) == 1
    assert touched[0].name == "processPayment"
    assert touched[0].class_name == "PaymentController"


def test_dependency_analyzer_resolves_relative_and_skips_npm_packages() -> None:
    summary = parse_js_ts_ast("src/controllers/PaymentController.ts", SAMPLE_TS)

    assert build_import_candidate_paths("src/controllers/PaymentController.ts", "express") == []

    known_paths = {
        "src/controllers/PaymentController.ts",
        "src/controllers/PaymentService.ts",
        "src/models/Payment.ts",
    }
    related = resolve_related_files(
        "src/controllers/PaymentController.ts",
        summary.imports,
        known_repo_paths=known_paths,
    )
    assert related == [
        "src/controllers/PaymentService.ts",
        "src/models/Payment.ts",
    ]
