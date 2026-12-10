import { readToken } from "../storage/token";
import { createClient } from "./client";
import { createMockFetch, type Scenario } from "./mock";

// EXPO_PUBLIC_* values are inlined into the bundle at build time: the base URL is public, a secret never goes here.
const baseUrl = process.env.EXPO_PUBLIC_API_BASE_URL ?? "";
const scenario = (process.env.EXPO_PUBLIC_MOCK_SCENARIO ?? "") as Scenario;

export const api = createClient(baseUrl, baseUrl ? fetch : createMockFetch(scenario), readToken);
