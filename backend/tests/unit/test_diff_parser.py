from app.analyzer.diff_parser import detect_language, is_supported_file, parse_unified_diff

SAMPLE_DIFF = """\
diff --git a/src/controllers/PaymentController.ts b/src/controllers/PaymentController.ts
index 1111111..2222222 100644
--- a/src/controllers/PaymentController.ts
+++ b/src/controllers/PaymentController.ts
@@ -10,4 +10,5 @@ export class PaymentController {
   async processPayment(paymentId: string) {
-    return this.paymentService.getStatus(paymentId);
+    const payment = await this.paymentService.getPayment(paymentId);
+    return payment.user.id;
   }
 }
diff --git a/README.md b/README.md
index 3333333..4444444 100644
--- a/README.md
+++ b/README.md
@@ -1,1 +1,2 @@
 # Payment API
+Updated docs
"""


def test_detect_language_supports_configured_languages() -> None:
    assert detect_language("src/app.ts") == "typescript"
    assert detect_language("src/Button.tsx") == "typescript"
    assert detect_language("src/utils.js") == "javascript"
    assert detect_language("src/Component.jsx") == "javascript"
    assert detect_language("backend/main.py") == "python"
    assert detect_language("src/Main.java") == "java"
    assert detect_language("public/index.html") == "html"
    assert is_supported_file("src/index.ts") is True
    assert is_supported_file("README.md") is False


def test_parse_unified_diff_extracts_changed_lines_and_skips_unsupported() -> None:
    parsed = parse_unified_diff(SAMPLE_DIFF)

    assert len(parsed.files) == 2
    assert parsed.skipped_files == ["README.md"]
    assert len(parsed.supported_files) == 1

    ts_file = parsed.supported_files[0]
    assert ts_file.file_path == "src/controllers/PaymentController.ts"
    assert ts_file.status == "modified"
    assert ts_file.language == "typescript"
    assert ts_file.changed_line_numbers == {11, 12}
    assert [line.diff_position for line in ts_file.added_lines] == [3, 4]
    assert ts_file.removed_lines[0].line_number == 11
