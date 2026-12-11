import type { Sdk } from "../../../web/ui/src/sdk";

const found = window.__PEMA_AGENT__;
if (!found) throw new Error("CNB Assistant runs inside the agent dashboard");
export const sdk: Sdk = found;
export const {api, ui} = found;
