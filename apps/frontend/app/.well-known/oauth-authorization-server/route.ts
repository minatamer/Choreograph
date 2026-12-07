import {configuredMcpIssuer, configuredMcpResources, mcpAuthorizationMetadata} from '@/lib/mcp-oauth';

export function GET(request: Request) {
  const headers = {'cache-control': 'no-store'};
  const resources = configuredMcpResources(process.env.CHOREOGRAPH_MCP_RESOURCE, process.env.CHOREOGRAPH_ORIGIN);
  if (!resources.customer) {
    return Response.json({error: 'invalid_target'}, {status: 404, headers});
  }
  try {
    const issuer = configuredMcpIssuer(process.env.CHOREOGRAPH_ORIGIN ?? 'http://127.0.0.1:45860');
    if (new URL(request.url).origin !== issuer) {
      return Response.json({error: 'invalid_request'}, {status: 400, headers});
    }
    return Response.json(mcpAuthorizationMetadata(issuer, Boolean(resources.business)), {headers});
  } catch {
    return Response.json({error: 'server_error'}, {status: 503, headers});
  }
}
