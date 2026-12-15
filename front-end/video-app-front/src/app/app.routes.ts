import { ActivatedRouteSnapshot, Routes } from '@angular/router';
import { videoMetadataResolver } from '@features/player/video-metadata.resolver';
import { authGuard, guestGuard } from '@core/auth/auth.guard';
import { ADMIN_ONLY } from '@core/constants/auth';


export const routes: Routes = [
  {
    path: 'login',
    title: 'Log in - Tagged Local Video App',
    loadComponent: () => import('@features/login/login').then(m => m.Login),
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
        loadComponent: () => import('@features/home/homepage').then(m => m.Homepage),
        data: { headerTitle: 'HomePage' }
      },
      {
        path: 'search',
        title: 'Search videos - Tagged Local Video App',
        data: { headerTitle: 'Search' },
        children: [
          { path: '', redirectTo: 'videos', pathMatch: 'full' },
          {
            path: 'videos',
            loadComponent: () => import('@features/search/video-search/video-search').then(m => m.VideoSearch),
          },
          {
            path: 'authors',
            title: 'Search authors - Tagged Local Video App',
            loadComponent: () => import('@features/search/author-search/author-search').then(m => m.AuthorSearch),
          },
        ],
      },
      {
        path: 'author/:name',
        title: (route: ActivatedRouteSnapshot) => `${route.paramMap.get('name')} - Tagged Local Video App`,
        loadComponent: () => import('@features/author/author').then(m => m.AuthorPage),
        data: { headerTitle: 'Author' }
      },
      {
        path: 'video/:id',
        loadComponent: () => import('@features/player/video-player').then(m => m.VideoPlayer),
        title: 'Video Player - Tagged Local Video App',
        runGuardsAndResolvers: 'paramsChange',
        resolve: {
          video: videoMetadataResolver
        }
      },
      {
        path: 'me',
        loadComponent: () => import('@features/me/me').then(m => m.Me),
        title: 'My Page - Tagged Local Video App',
        data: { headerTitle: 'My Page' },
        children: [
          { path: '', redirectTo: 'profile', pathMatch: 'full' },
          {
            path: 'profile',
            loadComponent: () => import('@features/me/profile/profile').then(m => m.Profile),
          },
          {
            path: 'history',
            loadComponent: () => import('@features/me/library-list/library-list').then(m => m.LibraryList),
            data: { list: 'history' },
          },
          {
            path: 'loved',
            loadComponent: () => import('@features/me/library-list/library-list').then(m => m.LibraryList),
            data: { list: 'loved' },
          },
          {
            path: 'settings',
            loadComponent: () => import('@features/me/settings/settings').then(m => m.Settings),
          },
        ],
      },
      {
        path: 'file-browser',
        loadComponent: () => import('@features/file-browser/file-browser').then(m => m.FileBrowser),
        title: 'File Browser - Tagged Local Video App',
        data: { headerTitle: 'File Browser', ...ADMIN_ONLY }
      },
      {
        path: 'management',
        loadComponent: () => import('@features/migration/management').then(m => m.Management),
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
