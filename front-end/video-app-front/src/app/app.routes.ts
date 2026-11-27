import { Routes } from '@angular/router';
import { VideoMetaDataResolver } from './route-resolver/video-player.resolver';
import { ADMIN_ONLY, authGuard, guestGuard } from './route-guards/auth.guard';

export const routes: Routes = [
  {
    path: 'login',
    title: 'Log in - Tagged Local Video App',
    loadComponent: () => import('./pages/login/login').then(m => m.Login),
    canActivate: [guestGuard],
    // Drawn without the sidebar and the header (App).
    data: { bare: true },
  },
  {
    // Every page but the login page needs a login; admin pages also need the admin role.
    path: '',
    canActivateChild: [authGuard],
    children: [
      {
        path: '',
        redirectTo: '/home',
        pathMatch: 'full',
      },
      {
        path: 'home',
        title: 'Home Page - Tagged Local Video App',
        loadComponent: () => import('./pages/homepage/homepage').then(m => m.Homepage),
        data: { headerTitle: 'HomePage' }
      },
      {
        path: 'search',
        title: 'Search videos - Tagged Local Video App',
        loadComponent: () => import('./pages/search/search').then(m => m.Search),
        data: { headerTitle: 'Search' }
      },
      {
        path: 'video/:id',
        loadComponent: () => import('./pages/video-player/video-player').then(m => m.VideoPlayer),
        title: 'Video Player - Tagged Local Video App',
        runGuardsAndResolvers: 'paramsChange',
        resolve: {
          video: VideoMetaDataResolver
        }
      },
      {
        path: 'file-browser',
        loadComponent: () => import('./pages/file-browser/file-browser').then(m => m.FileBrowser),
        title: 'File Browser - Tagged Local Video App',
        data: { headerTitle: 'File Browser', ...ADMIN_ONLY }
      },
      {
        path: 'management',
        loadComponent: () => import('./pages/management/management').then(m => m.Management),
        title: 'Management - Tagged Local Video App',
        data: { headerTitle: 'Management', ...ADMIN_ONLY }
      },
    ],
  },
  {
    path: '**',
    redirectTo: '/home',
  },
];
