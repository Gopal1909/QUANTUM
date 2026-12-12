import React, { useState } from 'react';
import { Layout } from './components/Layout';
import { OverviewPage } from './pages/OverviewPage';
import { MarketMonitorPage } from './pages/MarketMonitorPage';
import { StrategyLabPage } from './pages/StrategyLabPage';
import { PaperTerminalPage } from './pages/PaperTerminalPage';
import { ResearchHubPage } from './pages/ResearchHubPage';
import { BacktestingPage } from './pages/BacktestingPage';
import { PortfolioRiskPage } from './pages/PortfolioRiskPage';
import { MarketMakingPage } from './pages/MarketMakingPage';
import { OptionsAnalyticsPage } from './pages/OptionsAnalyticsPage';
import { MLRegistryPage } from './pages/MLRegistryPage';
import { DataHealthPage } from './pages/DataHealthPage';
import { ExperimentTrackerPage } from './pages/ExperimentTrackerPage';
import { AuditLogsPage } from './pages/AuditLogsPage';
import { SettingsPage } from './pages/SettingsPage';

export const App: React.FC = () => {
  const [activeTab, setActiveTab] = useState<string>('overview');

  const renderContent = () => {
    switch (activeTab) {
      case 'overview':
        return <OverviewPage />;
      case 'market':
        return <MarketMonitorPage />;
      case 'strategies':
        return <StrategyLabPage />;
      case 'paper':
        return <PaperTerminalPage />;
      case 'research':
        return <ResearchHubPage />;
      case 'backtests':
        return <BacktestingPage />;
      case 'portfolio':
        return <PortfolioRiskPage />;
      case 'market_making':
        return <MarketMakingPage />;
      case 'options':
        return <OptionsAnalyticsPage />;
      case 'ml':
        return <MLRegistryPage />;
      case 'data_health':
        return <DataHealthPage />;
      case 'experiments':
        return <ExperimentTrackerPage />;
      case 'audit':
        return <AuditLogsPage />;
      case 'settings':
        return <SettingsPage />;
      default:
        return <OverviewPage />;
    }
  };

  return (
    <Layout activeTab={activeTab} onTabChange={setActiveTab}>
      {renderContent()}
    </Layout>
  );
};

export default App;
