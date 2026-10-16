import { Routes } from '@angular/router';

export const routes: Routes = [
  { path: '', pathMatch: 'full', redirectTo: 'dashboard' },
  {
    path: 'dashboard',
    title: 'Dashboard | AIOps',
    loadComponent: () => import('./features/dashboard/dashboard').then((m) => m.Dashboard),
  },
  {
    path: 'alerts/:id',
    title: 'Alert details | AIOps',
    loadComponent: () => import('./features/alerts/alert-detail').then((m) => m.AlertDetail),
  },
  {
    path: 'alerts',
    title: 'Alerts | AIOps',
    loadComponent: () => import('./features/alerts/alerts').then((m) => m.Alerts),
  },
  {
    path: 'incidents/:id',
    title: 'Incident details | AIOps',
    loadComponent: () => import('./features/incidents/incident-detail').then((m) => m.IncidentDetail),
  },
  {
    path: 'incidents',
    title: 'Incidents | AIOps',
    loadComponent: () => import('./features/incidents/incidents').then((m) => m.Incidents),
  },
  {
    path: 'reports/:id',
    title: 'Report details | AIOps',
    loadComponent: () => import('./features/reports/report-detail').then((m) => m.ReportDetail),
  },
  {
    path: 'reports',
    title: 'Reports | AIOps',
    loadComponent: () => import('./features/reports/reports').then((m) => m.Reports),
  },
  { path: '**', redirectTo: 'dashboard' },
];
