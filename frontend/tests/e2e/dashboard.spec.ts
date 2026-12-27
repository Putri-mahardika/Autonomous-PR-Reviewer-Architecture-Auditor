import { expect, test } from "@playwright/test";

test.describe("Dashboard E2E", () => {
  test("redirects unauthenticated user from /dashboard to /login", async ({
    page,
  }) => {
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        status: 401,
        contentType: "application/json",
        body: JSON.stringify({
          error: { code: "missing_token", message: "Authentication required" },
        }),
      });
    });

    await page.goto("/dashboard");
    await expect(page).toHaveURL(/\/login/);
    await expect(
      page.getByRole("button", { name: /continue with github/i })
    ).toBeVisible();
  });

  test("renders overview, repositories, and review detail when authenticated", async ({
    page,
  }) => {
    await page.route("**/api/v1/auth/me", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          id: "00000000-0000-0000-0000-000000000001",
          github_user_id: 101,
          github_username: "developer01",
          email: "dev@example.com",
          avatar_url: null,
          created_at: "2026-12-24T00:00:00Z",
        }),
      });
    });

    await page.route("**/api/v1/repositories", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: [
            {
              id: "repo-1",
              github_repo_id: 123,
              full_name: "developer01/payment-api",
              default_branch: "main",
              private: false,
              is_active: true,
              webhook_configured: true,
              created_at: "2026-12-24T00:00:00Z",
            },
          ],
          total: 1,
        }),
      });
    });

    await page.route("**/api/v1/reviews", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          data: [
            {
              id: "rev-1",
              pull_request_id: "pr-1",
              head_sha: "abc1234def",
              trigger_action: "opened",
              status: "completed",
              model_name: "gemini-2.5-flash",
              started_at: "2026-12-24T00:00:00Z",
              completed_at: "2026-12-24T00:00:10Z",
              created_at: "2026-12-24T00:00:00Z",
              error_message: null,
            },
          ],
          total: 1,
        }),
      });
    });

    await page.route("**/api/v1/findings**", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({ data: [], total: 0 }),
      });
    });

    await page.goto("/dashboard");
    await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
    await expect(page.getByText("@developer01")).toBeVisible();
    await expect(page.getByText("abc1234")).toBeVisible();
  });
});
