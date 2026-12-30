import { MantineProvider, createTheme } from '@mantine/core';
import '@mantine/core/styles.css';
import '@mantine/dates/styles.css';
import '@mantine/dropzone/styles.css';
import { DatesProvider } from '@mantine/dates';
import { Notifications } from '@mantine/notifications';
import '@mantine/notifications/styles.css';
import '@mantine/spotlight/styles.css';
import { NuqsAdapter } from 'nuqs/adapters/react-router/v7';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { I18nextProvider } from 'react-i18next';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router';
import dayjs from 'dayjs';
import 'dayjs/locale/fi';

import i18n from '../i18n';
import { BracketSpotlight } from './components/modals/spotlight';
import { TestEnvironmentBanner } from './components/kyykka/test_environment_banner';
import HomePage from './pages';
import PlayerHomePage from './pages/kyykka/player_home';
import SeriesLoginPage from './pages/kyykka/series_login';
import BoardPage from './pages/kyykka/board';
import TeamPage from './pages/kyykka/team';
import NotFoundPage from './pages/404';
import ClubsPage from './pages/clubs';
import CreateAccountPage from './pages/create_account';
import CreateDemoAccountPage from './pages/demo';
import LoginPage from './pages/login';
import PasswordResetPage from './pages/password_reset';
import DashboardSchedulePage from './pages/tournaments/[id]/dashboard';
import DashboardNotFoundPage from './pages/tournaments/[id]/dashboard/dashboard_404';
import CourtsPresentPage from './pages/tournaments/[id]/dashboard/present/courts';
import StandingsPresentPage from './pages/tournaments/[id]/dashboard/present/standings';
import DashboardStandingsPage from './pages/tournaments/[id]/dashboard/standings';
import PlayersPage from './pages/tournaments/[id]/players';
import RankingsPage from './pages/tournaments/[id]/rankings';
import ResultsPage from './pages/tournaments/[id]/results';
import SchedulePage from './pages/tournaments/[id]/schedule';
import SettingsPage from './pages/tournaments/[id]/settings';
import StagesPage from './pages/tournaments/[id]/stages';
import SwissTournamentPage from './pages/tournaments/[id]/stages/swiss/[stage_item_id]';
import TeamsPage from './pages/tournaments/[id]/teams';
import UserPage from './pages/user';
import TeamMatchPage from './pages/kyykka/team_match';
import AuditPage from './pages/tournaments/[id]/audit';
import StandingsPage from './pages/tournaments/[id]/standings';
import TeamImportPage from './pages/tournaments/[id]/team_import';
import GroupDrawPage from './pages/tournaments/[id]/group_draw';
import TimetablePage from './pages/tournaments/[id]/timetable';

// Dates in Finnish by default, like the rest of the UI.
dayjs.locale(i18n.language === 'en' ? 'en' : 'fi');

const theme = createTheme({
  colors: {
    dark: [
      '#C1C2C5',
      '#A6A7AB',
      '#909296',
      '#5c5f66',
      '#373A40',
      '#2C2E33',
      '#25262b',
      '#1A1B1E',
      '#141517',
      '#101113',
    ],
  },
});

function AnalyticsScript() {
  if (import.meta.env.VITE_ANALYTICS_SCRIPT_SRC == null) {
    return null;
  }

  var script = document.createElement('script');
  script.setAttribute('async', '');
  script.setAttribute('data-domain', import.meta.env.VITE_ANALYTICS_DATA_DOMAIN);
  script.setAttribute('data-website-id', import.meta.env.VITE_ANALYTICS_DATA_WEBSITE_ID);
  script.setAttribute('src', import.meta.env.VITE_ANALYTICS_SCRIPT_SRC);
  document.head.appendChild(script);
}

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <NuqsAdapter>
      <BrowserRouter>
        <I18nextProvider i18n={i18n}>
          <MantineProvider defaultColorScheme="auto" theme={theme}>
            <DatesProvider
              settings={{ locale: i18n.language === 'en' ? 'en' : 'fi', firstDayOfWeek: 1 }}
            >
              <BracketSpotlight />
              <Notifications />
              <TestEnvironmentBanner />
              <Routes>
                <Route index element={<PlayerHomePage />} />
                <Route path="/sarja/:tournament_id" element={<SeriesLoginPage />} />
                <Route path="/sarja/:tournament_id/taulu" element={<BoardPage />} />
                <Route path="/joukkue" element={<TeamPage />} />
                <Route path="/joukkue/ottelu/:match_id" element={<TeamMatchPage />} />
                <Route path="/admin" element={<HomePage />} />
                <Route path="/admin/login" element={<LoginPage />} />
                <Route path="/login" element={<Navigate to="/admin/login" replace />} />
                <Route path="/clubs" element={<ClubsPage />} />
                <Route path="/demo" element={<CreateDemoAccountPage />} />
                <Route path="/user" element={<UserPage />} />
                <Route path="/password-reset" element={<PasswordResetPage />} />
                <Route path="/create-account" element={<CreateAccountPage />} />

                <Route path="/tournaments">
                  <Route path=":id">
                    <Route path="players" element={<PlayersPage />} />
                    <Route path="teams" element={<TeamsPage />} />
                    <Route path="tuonti" element={<TeamImportPage />} />
                    <Route path="lohkot" element={<GroupDrawPage />} />
                    <Route path="aikataulu" element={<TimetablePage />} />
                    <Route path="schedule" element={<SchedulePage />} />
                    <Route path="rankings" element={<RankingsPage />} />
                    <Route path="settings" element={<SettingsPage />} />
                    <Route path="results" element={<ResultsPage />} />
                    <Route path="sarjataulukot" element={<StandingsPage />} />
                    <Route path="loki" element={<AuditPage />} />
                    <Route path="stages">
                      <Route index element={<StagesPage />} />
                      <Route path="swiss/:stage_item_id" element={<SwissTournamentPage />} />
                    </Route>
                    <Route path="dashboard">
                      <Route index element={<DashboardSchedulePage />} />
                      <Route path="standings" element={<DashboardStandingsPage />} />
                      <Route path="present">
                        <Route path="courts" element={<CourtsPresentPage />} />
                        <Route path="standings" element={<StandingsPresentPage />} />
                      </Route>
                      <Route path="*" element={<DashboardNotFoundPage />} />
                    </Route>
                  </Route>
                </Route>
                <Route path="*" element={<NotFoundPage />} />
              </Routes>
            </DatesProvider>
          </MantineProvider>
        </I18nextProvider>
      </BrowserRouter>
    </NuqsAdapter>
  </StrictMode>,
);

AnalyticsScript();
