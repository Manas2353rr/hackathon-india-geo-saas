import { useState, useEffect } from 'react';
import { isLoggedIn } from './services/auth';
import { useDarkMode } from './hooks/useDarkMode';
import Login from './components/Login';
import Sidebar from './components/Sidebar';
import Header from './components/Header';
import Dashboard from './components/Dashboard';
import AddressValidation from './components/AddressValidation';
import FinancialInclusion from './components/FinancialInclusion';
import NaturalLanguageQuery from './components/NaturalLanguageQuery';
import Settings from './components/Settings';

type View = 'dashboard' | 'address' | 'financial' | 'query' | 'settings';

const viewTitles: Record<View, string> = {
  dashboard: 'Dashboard',
  address: 'Address Validation',
  financial: 'Financial Inclusion',
  query: 'AI Query',
  settings: 'Settings',
};

function App() {
  const [authenticated, setAuthenticated] = useState(false);
  const [activeView, setActiveView] = useState<View>('dashboard');
  const { isDark, toggle: toggleDarkMode } = useDarkMode();

  useEffect(() => {
    setAuthenticated(isLoggedIn());
  }, []);

  if (!authenticated) {
    return <Login onLogin={() => setAuthenticated(true)} />;
  }

  return (
    <div className={`min-h-screen transition-colors duration-300 ${isDark ? 'bg-gray-950' : 'bg-gray-50'}`}>
      <Sidebar activeView={activeView} onNavigate={(v) => setActiveView(v as View)} />

      <div className="ml-[260px]">
        <Header
          title={viewTitles[activeView]}
          onLogout={() => setAuthenticated(false)}
          isDark={isDark}
          onToggleDark={toggleDarkMode}
        />

        <main className="p-8">
          {activeView === 'dashboard' && <Dashboard isDark={isDark} />}
          {activeView === 'address' && <AddressValidation isDark={isDark} />}
          {activeView === 'financial' && <FinancialInclusion isDark={isDark} />}
          {activeView === 'query' && <NaturalLanguageQuery isDark={isDark} />}
          {activeView === 'settings' && <Settings />}
        </main>
      </div>
    </div>
  );
}

export default App;
