import { useEffect, useState } from 'react';
import { apiClient, clearStoredApiKey } from '../services/api';
import { getSession, logout } from '../services/auth';

interface HeaderProps {
  title: string;
  onLogout: () => void;
  isDark: boolean;
  onToggleDark: () => void;
}

export default function Header({ title, onLogout, isDark, onToggleDark }: HeaderProps) {
  const [apiStatus, setApiStatus] = useState<'checking' | 'connected' | 'disconnected'>('checking');
  const session = getSession();

  useEffect(() => {
    checkApiHealth();
    const interval = setInterval(checkApiHealth, 30000);
    return () => clearInterval(interval);
  }, []);

  const checkApiHealth = async () => {
    const result = await apiClient.checkHealth();
    setApiStatus(result.connected ? 'connected' : 'disconnected');
  };

  const handleLogout = () => {
    clearStoredApiKey();
    logout();
    onLogout();
  };

  return (
    <header className={`h-16 border-b flex items-center justify-between px-8 sticky top-0 z-20 transition-colors duration-300 ${
      isDark ? 'bg-gray-900 border-gray-800' : 'bg-white border-gray-200'
    }`}>
      {/* Page Title */}
      <h2 className={`text-lg font-semibold ${isDark ? 'text-white' : 'text-gray-900'}`}>
        {title}
      </h2>

      {/* Right side */}
      <div className="flex items-center gap-4">
        {/* API Status Pill */}
        <div className={`flex items-center gap-2 px-3 py-1.5 rounded-full border ${
          isDark ? 'bg-gray-800 border-gray-700' : 'bg-gray-50 border-gray-200'
        }`}>
          <div className={`w-2 h-2 rounded-full ${
            apiStatus === 'connected'
              ? 'bg-green-500 animate-pulse-dot'
              : apiStatus === 'disconnected'
              ? 'bg-red-500'
              : 'bg-yellow-500 animate-pulse'
          }`} />
          <span className={`text-xs font-medium ${
            apiStatus === 'connected'
              ? isDark ? 'text-green-400' : 'text-green-700'
              : apiStatus === 'disconnected'
              ? isDark ? 'text-red-400' : 'text-red-700'
              : isDark ? 'text-yellow-400' : 'text-yellow-700'
          }`}>
            {apiStatus === 'connected' && 'Connected'}
            {apiStatus === 'disconnected' && 'Disconnected'}
            {apiStatus === 'checking' && 'Checking...'}
          </span>
        </div>

        {/* Dark Mode Toggle Button */}
        <button
          onClick={onToggleDark}
          className={`relative w-12 h-7 rounded-full transition-colors duration-300 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 ${
            isDark ? 'bg-indigo-600' : 'bg-gray-300'
          }`}
          title={isDark ? 'Switch to light mode' : 'Switch to dark mode'}
          aria-label="Toggle dark mode"
        >
          <div className={`absolute top-1 w-5 h-5 rounded-full bg-white shadow transition-transform duration-300 flex items-center justify-center ${
            isDark ? 'translate-x-6' : 'translate-x-1'
          }`}>
            {isDark ? (
              <svg className="w-3 h-3 text-indigo-600" fill="currentColor" viewBox="0 0 20 20">
                <path d="M17.293 13.293A8 8 0 016.707 2.707a8.001 8.001 0 1010.586 10.586z" />
              </svg>
            ) : (
              <svg className="w-3 h-3 text-amber-500" fill="currentColor" viewBox="0 0 20 20">
                <path fillRule="evenodd" d="M10 2a1 1 0 011 1v1a1 1 0 11-2 0V3a1 1 0 011-1zm4 8a4 4 0 11-8 0 4 4 0 018 0zm-.464 4.95l.707.707a1 1 0 001.414-1.414l-.707-.707a1 1 0 00-1.414 1.414zm2.12-10.607a1 1 0 010 1.414l-.706.707a1 1 0 11-1.414-1.414l.707-.707a1 1 0 011.414 0zM17 11a1 1 0 100-2h-1a1 1 0 100 2h1zm-7 4a1 1 0 011 1v1a1 1 0 11-2 0v-1a1 1 0 011-1zM5.05 6.464A1 1 0 106.465 5.05l-.708-.707a1 1 0 00-1.414 1.414l.707.707zm1.414 8.486l-.707.707a1 1 0 01-1.414-1.414l.707-.707a1 1 0 011.414 1.414zM4 11a1 1 0 100-2H3a1 1 0 000 2h1z" clipRule="evenodd" />
              </svg>
            )}
          </div>
        </button>

        {/* Divider */}
        <div className={`h-6 w-px ${isDark ? 'bg-gray-700' : 'bg-gray-200'}`} />

        {/* User */}
        <div className="flex items-center gap-3">
          <div className={`w-8 h-8 rounded-full flex items-center justify-center ${
            isDark ? 'bg-indigo-900' : 'bg-indigo-100'
          }`}>
            <span className={`text-xs font-bold ${isDark ? 'text-indigo-300' : 'text-indigo-600'}`}>
              {(session?.name || 'U')[0].toUpperCase()}
            </span>
          </div>
          <span className={`text-sm font-medium hidden sm:block ${isDark ? 'text-gray-300' : 'text-gray-700'}`}>
            {session?.name || 'User'}
          </span>
          <button
            onClick={handleLogout}
            className={`p-1.5 rounded-lg transition-colors ${
              isDark ? 'text-gray-400 hover:text-red-400 hover:bg-gray-800' : 'text-gray-400 hover:text-red-600 hover:bg-gray-100'
            }`}
            title="Sign out"
          >
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
            </svg>
          </button>
        </div>
      </div>
    </header>
  );
}
