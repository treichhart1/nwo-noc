import React from 'react';
import SMSComplianceWorkspace from './SMSComplianceWorkspace';
import SupportWorkspace from './SupportWorkspace';
import SupportChannels from './SupportChannels';
import SupportConversations from './SupportConversations';
export default function SupportQueue(){return <section aria-label="Customer support queue"><SMSComplianceWorkspace/><SupportWorkspace/><SupportChannels/><SupportConversations/></section>;}
