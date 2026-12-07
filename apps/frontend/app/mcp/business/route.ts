import {createMcpRelay} from '@/lib/mcp-relay';

export const dynamic = 'force-dynamic';

const forward = createMcpRelay('/mcp/business');
export {forward as GET, forward as POST, forward as DELETE, forward as HEAD, forward as OPTIONS};
