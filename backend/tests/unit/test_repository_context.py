import base64

import httpx

from app.analyzer.repository import RepositoryContextBuilder
from app.github.client import GitHubClient

SAMPLE_DIFF = (
    "diff --git a/src/controllers/PaymentController.ts "
    "b/src/controllers/PaymentController.ts\n"
    "index 1111111..2222222 100644\n"
    "--- a/src/controllers/PaymentController.ts\n"
    "+++ b/src/controllers/PaymentController.ts\n"
    "@@ -1,4 +1,5 @@\n"
    ' import { PaymentService } from "../services/PaymentService";\n'
    " \n"
    " export class PaymentController {\n"
    "-  run() { return null; }\n"
    "+  async run(id: string) {\n"
    "+    return this.service.find(id);\n"
    "+  }\n"
    " }\n"
)


def _b64(text: str) -> str:
    return base64.b64encode(text.encode("utf-8")).decode("ascii")


async def test_repository_context_builder_fetches_at_head_sha_and_resolves_imports() -> None:
    requested_refs: list[str | None] = []

    controller_code = (
        'import { PaymentService } from "../services/PaymentService";\n'
        "\n"
        "export class PaymentController {\n"
        "  async run(id: string) {\n"
        "    return this.service.find(id);\n"
        "  }\n"
        "}\n"
    )
    service_code = (
        "export class PaymentService {\n"
        "  async find(id: string) { return { id }; }\n"
        "}\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        requested_refs.append(request.url.params.get("ref"))
        path = request.url.path
        if path.endswith("/contents/src/controllers/PaymentController.ts"):
            return httpx.Response(
                200,
                json={
                    "encoding": "base64",
                    "size": len(controller_code),
                    "content": _b64(controller_code),
                },
            )
        if path.endswith("/contents/src/services/PaymentService.ts"):
            return httpx.Response(
                200,
                json={
                    "encoding": "base64",
                    "size": len(service_code),
                    "content": _b64(service_code),
                },
            )
        return httpx.Response(404, json={"message": "Not Found"})

    gh_client = GitHubClient(token="test-token", transport=httpx.MockTransport(handler))
    builder = RepositoryContextBuilder(gh_client)

    ctx = await builder.build_context(
        owner="developer01",
        repo="payment-api",
        head_sha="abc123sha",
        raw_diff=SAMPLE_DIFF,
    )

    assert ctx.repository_full_name == "developer01/payment-api"
    assert ctx.head_sha == "abc123sha"
    assert ctx.languages == ["typescript"]
    assert len(ctx.changed_files) == 1
    assert [sym.name for sym in ctx.changed_files[0].touched_symbols] == ["run"]
    assert "4:   async run(id: string) {" in ctx.changed_files[0].numbered_content
    assert len(ctx.related_files) == 1
    assert ctx.related_files[0].file_path == "src/services/PaymentService.ts"
    assert ctx.related_files[0].imported_by == "src/controllers/PaymentController.ts"
    # Semua request file wajib terkunci pada head_sha yang direview
    assert requested_refs and all(ref == "abc123sha" for ref in requested_refs)
