import {createMcpRelay} from '@/lib/mcp-relay';

export const dynamic = 'force-dynamic';

const forward = createMcpRelay('/.well-known/oauth-protected-resource/mcp/business');
export {forward as GET, forward as HEAD, forward as OPTIONS};
