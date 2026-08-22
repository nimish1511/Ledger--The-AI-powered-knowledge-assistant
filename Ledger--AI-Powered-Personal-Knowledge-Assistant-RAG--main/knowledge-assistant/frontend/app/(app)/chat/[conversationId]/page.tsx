import { ChatInterface } from "@/components/ChatInterface";

export default function ConversationPage({ params }: { params: { conversationId: string } }) {
  return <ChatInterface conversationId={params.conversationId} />;
}
