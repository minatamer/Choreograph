import type {Metadata} from 'next';
import {notFound} from 'next/navigation';
import {connection} from 'next/server';
import {configuredMcpResources, mcpRoleForResource, parseMcpAuthorization} from '@/lib/mcp-oauth';
import {McpConsent} from './mcp-consent';

export const metadata: Metadata = {
  title: 'Connect an assistant | Choreograph',
  referrer: 'no-referrer',
  robots: {index: false, follow: false},
};

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  await connection();
  const resources = configuredMcpResources(
    process.env.CHOREOGRAPH_MCP_RESOURCE, process.env.CHOREOGRAPH_ORIGIN, process.env.CHOREOGRAPH_MCP_RELAY_ENDPOINT,
  );
  if (!resources.customer) notFound();
  const authorization = parseMcpAuthorization(await searchParams);
  const role = mcpRoleForResource(resources, authorization?.resource);
  return <McpConsent key={authorization?.state} authorization={role ? authorization : null} role={role ?? 'customer'}/>;
}
