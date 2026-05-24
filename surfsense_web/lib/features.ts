/**
 * Feature flag policy for the quant 研报 fork.
 *
 * env-config.ts owns raw NEXT_PUBLIC_* env access. This file owns the
 * derived policy — what surface the flag actually hides or shows.
 *
 * The quant beta ships with a deliberately tiny connector surface:
 *   - File Upload (lives in a separate popup; never gated here)
 *   - WeChat 公众号 article scraper (placeholder; impl lands in issue 0004)
 *   - Notion (research notes)
 *
 * Every other connector is hidden from the connector list page and the
 * source-add modal when QUANT_BETA is on. Backend connector code is NOT
 * removed — flip the flag off to re-expose the full catalog.
 */

import { EnumConnectorName } from "@/contracts/enums/connector";
import { isQuantBeta } from "./env-config";

export const QUANT_BETA_ALLOWED_CONNECTORS: ReadonlySet<string> = new Set([
	EnumConnectorName.NOTION_CONNECTOR,
	EnumConnectorName.WECHAT_CONNECTOR,
]);

/**
 * Returns true if a connector with the given type should be visible in the
 * connector catalog and source-add modal. When QUANT_BETA is off, every
 * connector is visible.
 */
export const isConnectorVisible = (connectorType: string | undefined | null): boolean => {
	if (!isQuantBeta()) return true;
	if (!connectorType) return false;
	return QUANT_BETA_ALLOWED_CONNECTORS.has(connectorType);
};
