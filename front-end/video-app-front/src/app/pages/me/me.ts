import { ChangeDetectionStrategy, Component, inject } from '@angular/core';
import { RouterLink, RouterLinkActive, RouterOutlet } from '@angular/router';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';
import { AuthService } from '../../services/auth-service/auth.service';

/** The user's own page: a navigation of its sub-pages beside the one open. */
@Component({
  selector: 'app-me',
  imports: [RouterLink, RouterLinkActive, RouterOutlet, MatButtonModule, MatIconModule],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './me.html',
})
export class Me {
  auth = inject(AuthService);

  readonly sections = [
    { path: '/me/profile', label: 'Profile', icon: 'badge' },
    { path: '/me/history', label: 'History', icon: 'history' },
    { path: '/me/loved', label: 'Loved', icon: 'favorite' },
    { path: '/me/settings', label: 'Settings', icon: 'settings' },
  ];
}
