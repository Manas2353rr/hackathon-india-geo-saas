import { useState, useRef, useEffect } from 'react';
import { useMutation } from '@tanstack/react-query';
import { apiClient } from '../services/api';
import { OrchestratorResponse, QueryRequest } from '../types';

interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: Date;
  agentsInvoked?: string[];
  traceId?: string;
}

export default function NaturalLanguageQuery({ isDark: _isDark }: { isDark?: boolean }) {
  const [query, setQuery] = useState('');
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [sessionId, setSessionId] = useState<string | undefined>(undefined);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages]);

  const mutation = useMutation({
    mutationFn: (request: QueryRequest) => apiClient.query(request),
    onSuccess: (data: OrchestratorResponse) => {
      setSessionId(data.session_id);
      setMessages((prev) => [
        ...prev,
        {
          id: data.trace_id,
          role: 'assistant',
          content: data.answer,
          timestamp: new Date(),
          agentsInvoked: data.agents_invoked,
          traceId: data.trace_id,
        },
      ]);
    },
    onError: (error: { message?: string }) => {
      setMessages((prev) => [
        ...prev,
        {
          id: `error-${Date.now()}`,
          role: 'assistant',
          content: `Error: ${error.message || 'Failed to process query. Please try again.'}`,
          timestamp: new Date(),
        },
      ]);
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!query.trim()) return;

    const userMessage: ChatMessage = {
      id: `user-${Date.now()}`,
      role: 'user',
      content: query,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMessage]);

    mutation.mutate({
      query: query.trim(),
      session_id: sessionId,
    });

    setQuery('');
  };

  const handleClearSession = () => {
    setMessages([]);
    setSessionId(undefined);
  };

  const exampleQueries = [
    'Find unbanked villages in Rajasthan',
    'What is the financial inclusion score for Chamba district?',
    'Validate address: Pangi village, Himachal Pradesh',
    'Which districts need bank branch expansion?',
    'Show PMJDY coverage for Bihar',
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-semibold text-gray-900">AI Query</h2>
          <p className="mt-1 text-sm text-gray-500">
            Ask questions about Indian banking geography in natural language. The orchestrator routes to specialized agents.
          </p>
        </div>
        {messages.length > 0 && (
          <button
            onClick={handleClearSession}
            className="text-sm text-gray-500 hover:text-red-600 font-medium transition-colors flex items-center gap-1.5"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
            </svg>
            Clear
          </button>
        )}
      </div>

      {/* Session Info */}
      {sessionId && (
        <div className="flex items-center gap-2 text-xs text-gray-400">
          <div className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-pulse-dot" />
          Session: {sessionId.slice(0, 8)}...
        </div>
      )}

      {/* Chat Messages */}
      <div className="bg-white rounded-xl shadow-sm border border-gray-100 overflow-hidden">
        <div className="h-[500px] overflow-y-auto p-6 space-y-4">
          {messages.length === 0 && (
            <div className="flex flex-col items-center justify-center h-full text-center">
              <div className="w-14 h-14 bg-indigo-50 rounded-2xl flex items-center justify-center mb-4">
                <svg className="w-7 h-7 text-indigo-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8 10h.01M12 10h.01M16 10h.01M9 16H5a2 2 0 01-2-2V6a2 2 0 012-2h14a2 2 0 012 2v8a2 2 0 01-2 2h-5l-5 5v-5z" />
                </svg>
              </div>
              <p className="text-gray-600 text-sm font-medium mb-1">Ask a question to get started</p>
              <p className="text-gray-400 text-xs mb-6">Powered by AI agents for banking intelligence</p>
              <div className="space-y-2">
                <p className="text-xs text-gray-400 font-medium">Try one of these:</p>
                <div className="flex flex-wrap gap-2 justify-center max-w-lg">
                  {exampleQueries.map((eq, idx) => (
                    <button
                      key={idx}
                      onClick={() => setQuery(eq)}
                      className="text-xs px-3 py-1.5 bg-gray-50 hover:bg-indigo-50 hover:text-indigo-700 border border-gray-200 hover:border-indigo-200 rounded-lg text-gray-600 transition-all"
                    >
                      {eq}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          )}

          {messages.map((msg) => (
            <div
              key={msg.id}
              className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
            >
              <div
                className={`max-w-[80%] rounded-2xl px-4 py-3 ${
                  msg.role === 'user'
                    ? 'bg-indigo-600 text-white'
                    : 'bg-gray-50 text-gray-900 border border-gray-100'
                }`}
              >
                <p className="text-sm whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                {msg.agentsInvoked && msg.agentsInvoked.length > 0 && (
                  <div className="mt-2 pt-2 border-t border-gray-200/50">
                    <div className="flex items-center gap-1.5">
                      <svg className="w-3 h-3 text-gray-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9.75 17L9 20l-1 1h8l-1-1-.75-3M3 13h18M5 17h14a2 2 0 002-2V5a2 2 0 00-2-2H5a2 2 0 00-2 2v10a2 2 0 002 2z" />
                      </svg>
                      <p className="text-xs text-gray-500">
                        {msg.agentsInvoked.join(', ')}
                      </p>
                    </div>
                  </div>
                )}
                {msg.traceId && (
                  <p className="text-xs text-gray-400 mt-1">
                    Trace: {msg.traceId.slice(0, 8)}...
                  </p>
                )}
                <p className={`text-xs mt-1.5 ${msg.role === 'user' ? 'text-indigo-200' : 'text-gray-400'}`}>
                  {msg.timestamp.toLocaleTimeString()}
                </p>
              </div>
            </div>
          ))}

          {/* Loading indicator */}
          {mutation.isPending && (
            <div className="flex justify-start">
              <div className="bg-gray-50 border border-gray-100 rounded-2xl px-4 py-3">
                <div className="flex items-center gap-2">
                  <div className="flex space-x-1">
                    <div className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }} />
                    <div className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }} />
                    <div className="w-2 h-2 bg-indigo-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }} />
                  </div>
                  <span className="text-xs text-gray-500">Processing query...</span>
                </div>
              </div>
            </div>
          )}

          <div ref={messagesEndRef} />
        </div>

        {/* Input */}
        <form onSubmit={handleSubmit} className="border-t border-gray-100 p-4 bg-gray-50/50">
          <div className="flex gap-3">
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask about Indian banking geography..."
              disabled={mutation.isPending}
              className="flex-1 rounded-lg border border-gray-300 px-4 py-2.5 text-sm shadow-sm placeholder:text-gray-400 focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20 focus:outline-none transition-all disabled:opacity-50 disabled:bg-gray-50"
            />
            <button
              type="submit"
              disabled={mutation.isPending || !query.trim()}
              className="inline-flex items-center px-5 py-2.5 bg-indigo-600 hover:bg-indigo-700 text-white text-sm font-medium rounded-lg shadow-sm transition-all duration-200 disabled:opacity-50 disabled:cursor-not-allowed focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:ring-offset-2"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 19l9 2-9-18-9 18 9-2zm0 0v-8" />
              </svg>
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
