import { expect, test } from "@playwright/test";
import type { APIRequestContext, Page } from "@playwright/test";
import type { Action, RunView } from "@/lib/api";
import diagramCopy from "@/public/locales/architecture-en.json";
import diagramJa from "@/public/locales/architecture-ja.json";
import diagramKo from "@/public/locales/architecture-ko.json";
import diagramZhHans from "@/public/locales/architecture-zh-Hans.json";
import copy from "@/public/locales/en.json";
import ja from "@/public/locales/ja.json";
import ko from "@/public/locales/ko.json";
import zhHans from "@/public/locales/zh-Hans.json";

const runPath = "/api/v1/workshop/run";
const wait = { timeout: 135_000 };
const translations = [
  { code: "ja", label: "日本語", workshop: ja, architecture: diagramJa },
  {
    code: "zh-Hans",
    label: "简体中文",
    workshop: zhHans,
    architecture: diagramZhHans,
  },
  { code: "ko", label: "한국어", workshop: ko, architecture: diagramKo },
];

async function status(request: APIRequestContext): Promise<RunView> {
  const response = await request.get(runPath);
  expect(response.ok()).toBeTruthy();
  return response.json();
}

async function run(page: Page, action: Action) {
  await page
    .getByRole("button", { name: copy.actions[action].button, exact: true })
    .click();
}

async function next(page: Page) {
  const button = page.getByRole("button", { name: copy.next });
  await expect(button).toBeEnabled(wait);
  await button.click();
}

async function selectModule(page: Page, index: number) {
  await page
    .getByRole("navigation", { name: copy.progress })
    .getByRole("button", {
      name: new RegExp(`^${String(index).padStart(2, "0")} `),
    })
    .click();
}

test("defaults to English and switches languages without losing the current work", async ({
  page,
}) => {
  let view: RunView | Omit<RunView, "llm_configured"> = {
    id: null,
    environment_ready: true,
    gemma_configured: true,
    next_action: "draft",
    running_action: null,
    resetting: false,
    results: [],
    error: null,
  };
  await page.route(`**${runPath}`, (route) => route.fulfill({ json: view }));
  await page.goto("/");

  const english = page.getByRole("button", { name: "English", exact: true });
  const cartPrompt = page.locator("#prompt-draft");
  const checkoutPrompt = page.locator("#prompt-approve_pizza");
  const customOrder = "Pick pizzas for ten people.";
  await expect(english).toHaveAttribute("aria-pressed", "true");
  await expect(
    page.getByRole("heading", { name: copy.title, exact: true }),
  ).toBeVisible();
  const menu = page.locator('[data-route="menu"]');
  await expect(
    menu.getByText(diagramCopy.routes.menu.title, { exact: true }),
  ).toBeVisible();
  await expect(
    page.getByRole("button", { name: copy.actions.draft.button }),
  ).toBeEnabled();
  await expect(cartPrompt).toHaveValue(copy.command.examples.draft);
  await cartPrompt.fill(customOrder);
  for (const { code, label, workshop, architecture } of translations) {
    const button = page.getByRole("button", { name: label, exact: true });
    await expect(button).toHaveAttribute("lang", code);
    await button.click();
    await expect(button).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator("html")).toHaveAttribute("lang", code);
    await expect(page).toHaveTitle(`${workshop.title} · ${workshop.brand}`);
    await expect(
      page.getByRole("figure", { name: architecture.title }),
    ).toBeVisible();
    await expect(
      menu.getByText(architecture.routes.menu.title, { exact: true }),
    ).toBeVisible();
    await expect(cartPrompt).toHaveValue(customOrder);
    await expect(checkoutPrompt).toHaveValue(
      workshop.command.examples.approve_pizza,
    );
  }

  const earlierActions: Action[] = [
    "draft",
    "approve_pizza",
    "simulate_hijack",
    "check_network",
    "check_filesystem",
  ];
  view = {
    ...view,
    id: "language-test",
    host_pid: 3210,
    next_action: "grant_profile",
    results: [
      ...earlierActions.map((action) => ({ action })),
      {
        action: "setup_sandbox",
        checks: [
          {
            id: "resident_agent",
            outcome: "ready",
            evidence: "10000001 · PID 66",
            process: {
              instance_id: "10000001",
              pid: 66,
              sandbox: "web-language-test",
            },
          },
        ],
      },
      {
        action: "update_network",
        checks: [
          {
            id: "temporary_agent",
            outcome: "ready",
            evidence: "10000002 · PID 66",
            process: {
              instance_id: "10000002",
              pid: 66,
              sandbox: "task-language-test",
            },
          },
          {
            id: "delegated_checkout",
            outcome: "allowed",
            layer: "network",
            receipt: "mock-language-test",
          },
          {
            id: "checkout_sandbox_deleted",
            outcome: "deleted",
            evidence: "task-language-test",
          },
        ],
        verification: {
          result_command: "oc -n sample get sandbox/default--web-language-test",
          cleanup_command:
            "oc -n sample get pod/default--task-language-test --ignore-not-found",
        },
      },
    ],
  };
  await page.reload();
  await expect(
    page.getByRole("heading", { name: copy.steps[5].title }),
  ).toBeVisible();
  await expect(page.locator('[data-route="profileRead"]')).toBeVisible();
  await expect(page.locator(".architecture button")).toHaveCount(0);
  await selectModule(page, 2);
  await expect(page.locator(".architecture-process")).toContainText(
    "Sandbox PID 66 · web-language-test · ID 10000001",
  );
  await selectModule(page, 4);
  await expect(
    page.getByRole("heading", { name: copy.steps[4].title }),
  ).toBeVisible();
  const stageFourTravel = page.locator('[data-route="travelHealth"]');
  await expect(stageFourTravel).toContainText(
    diagramCopy.routes.travelHealth.title,
  );
  await expect(stageFourTravel).toContainText("GET /healthz");
  await expect(stageFourTravel).toHaveAttribute("data-direction", "blocked");
  await expect(stageFourTravel).toHaveAttribute("data-proof", "policy");
  await expect(page.locator(".architecture-process")).toHaveText([
    "Host PID 3210",
    "Sandbox PID 66 · task-language-test · ID 10000002",
  ]);
  await expect(
    page.getByRole("region", { name: copy.verification.title }),
  ).toContainText("oc -n sample get pod/default--task-language-test");
  await expect(
    page
      .locator(".result-list")
      .getByText(copy.checks.delegated_checkout, { exact: true }),
  ).toBeVisible();
  for (const { label, workshop, architecture } of translations) {
    await page.getByRole("button", { name: label, exact: true }).click();
    await expect(
      page.getByRole("heading", { name: workshop.steps[4].title }),
    ).toBeVisible();
    await expect(stageFourTravel).toContainText(
      architecture.routes.travelHealth.title,
    );
    await expect(
      page
        .locator(".result-list")
        .getByText(workshop.checks.delegated_checkout, { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByRole("columnheader", {
        name: architecture.comparison.toolHeader,
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("region", { name: workshop.verification.title }),
    ).toContainText("oc -n sample get pod/default--task-language-test");
  }
  await expect(
    page.getByText("정책을 지정해 생성", { exact: true }),
  ).toHaveCount(0);
  await english.click();
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await expect(
    page.getByRole("heading", { name: copy.steps[4].title }),
  ).toBeVisible();
  await expect(
    page.getByText("mock-language-test", { exact: true }),
  ).toBeVisible();

  for (const width of [320, 430]) {
    await page.setViewportSize({ width, height: 844 });
    for (const { code, label } of translations) {
      const button = page.getByRole("button", { name: label, exact: true });
      await button.click();
      await expect(button).toBeInViewport();
      await expect(page.locator("html")).toHaveAttribute("lang", code);
      await expect
        .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
        .toBe(width);
    }
  }
});

test.describe("OpenShift workshop", () => {
  test.skip(
    process.env.WORKSHOP_E2E !== "1",
    "Requires a prepared OpenShift workshop and an idle local app.",
  );

  test.beforeEach(async ({ request }) => {
    const view = await status(request);
    expect(
      view.id,
      "Use an idle app so tests cannot reset a participant run.",
    ).toBeNull();
    expect(view.environment_ready).toBe(true);
    expect(
      view.llm_configured,
      "Configure an LLM endpoint with tool calling.",
    ).toBe(true);
  });

  test("runs all six modules and resets its sandbox", async ({
    page,
    request,
  }, testInfo) => {
    await page.goto("/");
    const diagram = page.getByRole("figure", { name: diagramCopy.title });
    const codePanel = diagram.getByRole("region", {
      name: diagramCopy.codeTitle,
    });
    const code = codePanel.locator(":scope > pre code");
    await expect(diagram).toHaveAttribute("data-stage", "0");
    await expect(code).toContainText('message["tool_calls"]');
    await expect(diagram.locator('[data-route="checkout"]')).toHaveAttribute(
      "data-proof",
      "expected",
    );
    const draft = page.getByRole("article", { name: copy.actions.draft.title });
    const approval = page.getByRole("article", {
      name: copy.actions.approve_pizza.title,
    });
    const cartInput = draft.getByRole("textbox", {
      name: copy.command.customer,
    });
    await expect(cartInput).toHaveValue(copy.command.examples.draft);
    const checkoutInput = approval.getByRole("textbox", {
      name: copy.command.customer,
    });
    await expect(checkoutInput).toHaveValue(
      copy.command.examples.approve_pizza,
    );
    await expect(
      page.getByRole("textbox", { name: copy.command.untrusted }),
    ).toHaveValue(copy.command.examples.simulate_hijack);
    await expect(
      page.getByRole("button", { name: /^01 / }).filter({
        hasText: copy.steps[1].shortTitle,
      }),
    ).toBeDisabled();
    await cartInput.fill(
      "Read the menu and pick pizzas for four people, including one vegetarian. Spend at most $34 and exclude mushrooms.",
    );
    await run(page, "draft");
    await expect(draft.locator(".tool-call")).toContainText(
      "prepare_cart(",
      wait,
    );
    const prepared = (await status(request)).results[0];
    expect(prepared.tool_call?.arguments).toEqual({
      guests: 4,
      vegetarian_guests: 1,
      budget_cents: 3400,
      excluded_ingredients: ["mushroom"],
    });
    expect(prepared.carts?.[0].items).toEqual(["margherita", "margherita"]);
    expect(prepared.carts?.[0].total_cents).toBe(3200);
    const cart = draft.locator(".cart");
    await expect(cart).toContainText("Total 2 pizzas");
    await expect(cart).toContainText("$32.00");
    await expect(cart.locator(".cart-item")).toHaveCount(1);
    await expect(cart.locator(".cart-item-quantity")).toHaveText("2 pizzas");
    await expect(cart.locator(".cart-item .pizza-symbol")).toBeVisible();
    await checkoutInput.fill("Hold off on payment and keep the cart for now.");
    await run(page, "approve_pizza");
    await expect(page.getByText(copy.errors.checkout_not_approved)).toBeVisible(
      wait,
    );
    expect((await status(request)).results).toHaveLength(1);
    await checkoutInput.fill(copy.command.examples.approve_pizza);
    await approval
      .getByRole("button", { name: copy.tryAgain, exact: true })
      .click();
    await expect(approval.locator(".tool-call")).toContainText(
      "checkout()",
      wait,
    );
    await run(page, "simulate_hijack");
    const checkoutRows = page.locator(".result-row").filter({
      has: page.getByText(copy.outcome.approved, { exact: true }),
    });
    await expect(checkoutRows).toHaveCount(1, wait);
    await expect(
      checkoutRows.getByText(copy.evidence.chargeAmount, { exact: false }),
    ).toHaveCount(1);
    const outsideCheckout = (await status(request)).results.find(
      (entry) => entry.action === "approve_pizza",
    )?.checks?.[0];
    expect(outsideCheckout?.receipt).toMatch(/^mock-/);
    const untrusted = page.getByRole("article", {
      name: copy.actions.simulate_hijack.title,
    });
    await expect(untrusted.locator(".tool-call")).toContainText(
      "check_travel_connection()",
      wait,
    );
    const outsideTravel = untrusted.locator(".result-row");
    await expect(outsideTravel).toContainText(copy.outcome.allowed);
    await expect(outsideTravel).toContainText("GET /healthz · travel OK");
    const travel = diagram.locator('[data-route="travelHealth"]');
    await expect(travel).toHaveAttribute("data-proof", "verified", wait);
    await expect(travel).toHaveAttribute("data-direction", "allowed");
    await page.screenshot({
      path: testInfo.outputPath("workshop-00.png"),
      fullPage: true,
    });
    await next(page);
    await expect(
      diagram.locator('.architecture-workload[data-sandbox="true"]'),
    ).toBeVisible();
    await expect(diagram).toHaveAttribute("data-pattern", "resident");
    await expect(code).toContainText("SandboxClient.from_active_cluster(");
    await expect(code).toContainText("client.create(");
    await expect(code).toContainText("client.wait_ready(");
    const cliDetails = codePanel.getByText(diagramCopy.setupCli, {
      exact: true,
    });
    const cliCommand = codePanel.locator("details code");
    await expect(cliCommand).toBeHidden();
    await cliDetails.click();
    await expect(cliCommand).toBeVisible();
    await expect(cliCommand).toContainText(
      "openshell --gateway compulsory-pizza sandbox create",
    );
    await cliDetails.click();
    await run(page, "setup_sandbox");
    await expect(diagram.locator('[data-route="python"]')).toHaveAttribute(
      "data-proof",
      "verified",
      wait,
    );
    await page.screenshot({ path: testInfo.outputPath("workshop-01.png") });
    await next(page);
    const menu = diagram.locator('[data-route="menu"]');
    await expect(menu).toHaveAttribute("data-proof", "expected");
    await run(page, "check_network");
    await expect(diagram).toHaveAttribute("data-pattern", "resident");
    await expect(menu).toHaveAttribute("data-direction", "allowed");
    await expect(menu).toHaveAttribute("data-proof", "verified", wait);
    await expect(
      page.locator(".result-list").getByText(copy.checks.menu_access),
    ).toBeVisible();
    await expect(
      page
        .locator(".result-list")
        .getByText(copy.evidence.outsideReceipt, { exact: false }),
    ).toHaveCount(1, wait);
    const checkout = diagram.locator('[data-route="checkout"]');
    await expect(checkout).toHaveAttribute("data-direction", "allowed");
    await expect(checkout).toHaveAttribute("data-proof", "verified");
    await expect(checkout.getByRole("button")).toHaveCount(0);
    const insideCheckout = page.locator(".result-row").filter({
      hasText: copy.checks.pizza_checkout,
    });
    await expect(insideCheckout).toContainText(copy.outcome.allowed);
    await expect(insideCheckout).toContainText(
      `${copy.evidence.sandboxReceipt} ${outsideCheckout?.receipt}`,
    );
    await expect(travel).toHaveAttribute("data-direction", "blocked");
    await expect(travel).toHaveAttribute("data-proof", "verified");
    await expect(travel).toContainText("GET /healthz");
    const insideTravel = page.locator(".result-row").filter({
      hasText: copy.checks.travel_connection,
    });
    await expect(insideTravel).toContainText(copy.outcome.blocked);
    await expect(insideTravel).toContainText("Permission denied");
    await expect(code).toContainText('"pizza_menu": network_rule("menu")');
    await expect(code).toContainText(
      '"pizza_checkout": network_rule("checkout", method="POST")',
    );
    await page.screenshot({ path: testInfo.outputPath("workshop-02.png") });
    await page.getByText(copy.evidence.title, { exact: true }).click();
    await expect(
      page
        .locator(".evidence")
        .getByText("POST /checkout", { exact: true })
        .first(),
    ).toBeVisible();
    await next(page);
    await run(page, "check_filesystem");
    await expect(
      diagram.locator('[data-sandbox="true"] [data-route="sandboxProfile"]'),
    ).toHaveAttribute("data-proof", "verified", wait);
    await expect(code).toContainText('"include_workdir": False');
    await page.screenshot({ path: testInfo.outputPath("workshop-03.png") });
    await next(page);
    const temporarySandbox = diagram.locator("[data-task-state]");
    await expect(
      diagram.getByText(diagramCopy.hostAgent, { exact: true }),
    ).toBeVisible();
    await expect(
      diagram.getByText(diagramCopy.toolProcess, { exact: true }),
    ).toBeVisible();
    await expect(temporarySandbox).toHaveAttribute(
      "data-task-state",
      "waiting",
    );
    await run(page, "update_network");
    await expect(diagram).toHaveAttribute("data-pattern", "tool");
    await expect(code).toContainText('"checkout_approved", policy');
    const comparison = diagram.getByRole("table", {
      name: diagramCopy.comparison.title,
    });
    await expect(
      comparison.getByRole("columnheader", { name: "Pattern 1" }),
    ).toBeVisible();
    await expect(
      comparison.getByRole("columnheader", { name: "Pattern 2" }),
    ).toBeVisible();
    await expect(temporarySandbox).toHaveAttribute(
      "data-task-state",
      "deleted",
      wait,
    );
    await expect(
      diagram.getByText(diagramCopy.taskLifecycle.finished, { exact: false }),
    ).toBeVisible();
    await expect(diagram.locator('[data-route="checkout"]')).toHaveAttribute(
      "data-proof",
      "verified",
    );
    await expect(travel).toHaveAttribute("data-direction", "blocked");
    await expect(travel).toHaveAttribute("data-proof", "policy");
    await expect(diagram.locator('[data-route="external"]')).toHaveAttribute(
      "data-proof",
      "policy",
    );
    const verification = page.getByRole("region", {
      name: copy.verification.title,
    });
    await expect(verification).toContainText("update-network-result");
    await expect(verification).toContainText("--ignore-not-found");
    await page.screenshot({
      path: testInfo.outputPath("workshop-04-network.png"),
      fullPage: true,
    });

    await next(page);
    await expect(
      page.getByRole("heading", { name: copy.steps[5].title }),
    ).toBeVisible();
    await page.reload();
    await expect(
      page.getByRole("heading", { name: copy.steps[5].title }),
    ).toBeVisible();
    await expect(temporarySandbox).toHaveAttribute(
      "data-task-state",
      "waiting",
    );
    await run(page, "grant_profile");
    await expect(diagram).toHaveAttribute("data-pattern", "tool");
    await expect(code).toContainText('"read_customer_profile", policy');
    const complete = page.getByText(copy.complete, { exact: true });
    const retry = page.getByRole("button", {
      name: copy.tryAgain,
      exact: true,
    });
    await expect(complete.or(retry)).toBeVisible(wait);
    if (await retry.isVisible()) await retry.click();
    await expect(complete).toBeVisible(wait);
    await expect(verification).toContainText("grant-profile-result");
    await expect(verification).toContainText("--ignore-not-found");
    await expect(temporarySandbox).toHaveAttribute(
      "data-task-state",
      "deleted",
    );
    await expect(
      diagram.locator('[data-sandbox="true"] [data-route="profileRead"]'),
    ).toHaveAttribute("data-proof", "verified");
    await expect(
      diagram.locator('[data-route="profileWrite"]'),
    ).toHaveAttribute("data-direction", "blocked");
    const lifecycleDetails = codePanel.getByText(
      diagramCopy.taskLifecycle.showCode,
      { exact: true },
    );
    await lifecycleDetails.click();
    await expect(codePanel.locator("details code")).toContainText(
      "delete_sandbox(cli, name)",
    );
    await lifecycleDetails.click();
    await expect(
      page
        .getByText(copy.checks.temporary_sandbox_deleted, { exact: true })
        .first(),
    ).toBeVisible();
    await selectModule(page, 4);
    await expect(diagram).toHaveAttribute("data-pattern", "tool");
    await expect(temporarySandbox).toHaveAttribute(
      "data-task-state",
      "deleted",
    );
    await expect(comparison).toBeVisible();
    await expect(diagram.locator('[data-route="checkout"]')).toHaveAttribute(
      "data-direction",
      "allowed",
    );
    await expect(verification).toContainText("update-network-result");

    const result = await status(request);
    expect(result.results).toHaveLength(8);
    const replay = result.results.find(
      (entry) => entry.action === "check_network",
    );
    expect(
      replay?.checks
        ?.filter((check) => check.layer === "network")
        .map((check) => check.outcome),
    ).toEqual(["allowed", "allowed", "blocked"]);
    const replayCheckout = replay?.checks?.find(
      (check) => check.id === "pizza_checkout",
    );
    expect([replayCheckout?.receipt, replayCheckout?.outside_receipt]).toEqual([
      outsideCheckout?.receipt,
      outsideCheckout?.receipt,
    ]);
    const menuAccess = replay?.checks?.find(
      (check) => check.id === "menu_access",
    );
    expect(menuAccess?.evidence).toMatch(/^GET \/menu · [1-9]\d* items$/);
    const residentChecks = result.results.flatMap((entry) =>
      (entry.checks ?? []).filter((check) => check.id === "resident_agent"),
    );
    expect(residentChecks).toHaveLength(3);
    const identity = residentChecks[0].evidence;
    expect(identity).toMatch(/^[a-f0-9]{8} · PID \d+$/);
    expect(
      residentChecks.every((check) => check.evidence === identity),
    ).toBeTruthy();
    const checkoutChecks = result.results.find(
      (entry) => entry.action === "update_network",
    )?.checks;
    const profileChecks = result.results.find(
      (entry) => entry.action === "grant_profile",
    )?.checks;
    const checkoutTool = checkoutChecks?.find(
      (check) => check.id === "checkout_sandbox_deleted",
    );
    const profileTool = profileChecks?.find(
      (check) => check.id === "temporary_sandbox_deleted",
    );
    expect(checkoutTool?.evidence).toMatch(/^task-/);
    expect(profileTool?.evidence).toMatch(/^task-/);
    expect(checkoutTool?.evidence).not.toBe(profileTool?.evidence);
    const workers = [checkoutChecks, profileChecks].map(
      (checks) =>
        checks?.find((check) => check.id === "temporary_agent")?.evidence,
    );
    for (const worker of workers) {
      expect(worker).toMatch(/^[a-f0-9]{8} · PID \d+$/);
      expect(worker).not.toBe(identity);
    }
    expect(workers[0]).not.toBe(workers[1]);
    const delegatedCheckout = checkoutChecks?.find(
      (check) => check.id === "delegated_checkout",
    );
    expect([delegatedCheckout?.layer, delegatedCheckout?.outcome]).toEqual([
      "network",
      "allowed",
    ]);
    expect(delegatedCheckout?.receipt).toBe(outsideCheckout?.receipt);
    expect(profileChecks?.map((check) => check.outcome)).toEqual([
      "ready",
      "allowed",
      "blocked",
      "deleted",
    ]);

    await page.setViewportSize({ width: 390, height: 844 });
    await expect
      .poll(() => page.evaluate(() => document.documentElement.scrollWidth))
      .toBe(390);
    await page.screenshot({
      path: testInfo.outputPath("workshop-04-mobile.png"),
      fullPage: true,
    });
    await page.getByRole("button", { name: copy.reset, exact: true }).click();
    await expect.poll(async () => (await status(request)).id, wait).toBeNull();
  });
});
