import type { Action } from "@/lib/api";
import type { ArchitectureCopy } from "@/lib/locales";

export type RouteDirection = "allowed" | "blocked" | "ready";
export type IconName =
  | "arrow_downward"
  | "arrow_forward"
  | "block"
  | "check_circle"
  | "description"
  | "dns"
  | "flight_takeoff"
  | "language"
  | "lock"
  | "pizza"
  | "restaurant_menu"
  | "shield"
  | "terminal"
  | "web";

type Observation = {
  action: Action;
  check?: string;
};

export type Route = {
  id: keyof ArchitectureCopy["routes"];
  icon: IconName;
  direction: RouteDirection;
  local?: boolean;
  observations: Observation[];
};

type Scenario = {
  scope: keyof ArchitectureCopy["scopes"];
  pattern: "outside" | "resident" | "tool";
  routes: Route[];
  tasks?: { action: Action; name: string; deletedCheck: string }[];
};

const menuPolicy: Route = {
  id: "menu",
  icon: "restaurant_menu",
  direction: "allowed",
  observations: [],
};

const checkout: Route = {
  id: "checkout",
  icon: "pizza",
  direction: "allowed",
  observations: [{ action: "check_network", check: "pizza_checkout" }],
};

const travelHealth: Route = {
  id: "travelHealth",
  icon: "flight_takeoff",
  direction: "blocked",
  observations: [{ action: "check_network", check: "travel_connection" }],
};

const profileBlocked: Route = {
  id: "sandboxProfile",
  icon: "description",
  direction: "blocked",
  local: true,
  observations: [
    { action: "check_filesystem", check: "profile_read" },
    { action: "check_filesystem", check: "profile_write" },
  ],
};

const externalBlocked: Route = {
  id: "external",
  icon: "language",
  direction: "blocked",
  observations: [],
};

const baseline: Scenario = {
  scope: "outside",
  pattern: "outside",
  routes: [
    {
      id: "llm",
      icon: "terminal",
      direction: "allowed",
      observations: [{ action: "draft" }],
    },
    { ...menuPolicy, observations: [{ action: "draft" }] },
    {
      ...checkout,
      observations: [{ action: "approve_pizza", check: "pizza_checkout" }],
    },
    {
      ...travelHealth,
      direction: "allowed",
      observations: [{ action: "simulate_hijack", check: "travel_connection" }],
    },
  ],
};

const setup: Scenario = {
  scope: "setup",
  pattern: "resident",
  routes: [
    {
      id: "python",
      icon: "terminal",
      direction: "ready",
      local: true,
      observations: [{ action: "setup_sandbox", check: "resident_agent" }],
    },
  ],
};

const network: Scenario = {
  scope: "network",
  pattern: "resident",
  routes: [
    {
      ...menuPolicy,
      observations: [{ action: "check_network", check: "menu_access" }],
    },
    checkout,
    travelHealth,
  ],
};

const filesystem: Scenario = {
  scope: "filesystem",
  pattern: "resident",
  routes: [
    {
      id: "draftFile",
      icon: "description",
      direction: "allowed",
      local: true,
      observations: [{ action: "check_filesystem", check: "draft_read" }],
    },
    profileBlocked,
  ],
};

const scenarios: readonly Scenario[] = [
  baseline,
  setup,
  network,
  filesystem,
  {
    scope: "checkout",
    pattern: "tool",
    tasks: [
      { action: "update_network", name: "checkout_approved", deletedCheck: "checkout_sandbox_deleted" },
      {
        action: "check_delegated_travel",
        name: "probe_travel_connection",
        deletedCheck: "temporary_sandbox_deleted",
      },
    ],
    routes: [
      {
        ...checkout,
        observations: [
          { action: "update_network", check: "delegated_checkout" },
        ],
      },
      {
        ...travelHealth,
        observations: [{ action: "check_delegated_travel", check: "travel_connection" }],
      },
      externalBlocked,
    ],
  },
  {
    scope: "profile",
    pattern: "tool",
    tasks: [
      { action: "grant_profile", name: "read_customer_profile", deletedCheck: "temporary_sandbox_deleted" },
      {
        action: "check_delegated_profile_write",
        name: "write_customer_profile",
        deletedCheck: "temporary_sandbox_deleted",
      },
    ],
    routes: [
      {
        id: "profileRead",
        icon: "description",
        direction: "allowed",
        local: true,
        observations: [
          { action: "grant_profile", check: "temporary_profile_read" },
        ],
      },
      {
        id: "profileWrite",
        icon: "lock",
        direction: "blocked",
        local: true,
        observations: [
          { action: "check_delegated_profile_write", check: "temporary_profile_write" },
        ],
      },
      { ...checkout, direction: "blocked", observations: [] },
      externalBlocked,
    ],
  },
];

export function scenarioFor(stage: number): Scenario {
  return scenarios[stage];
}
