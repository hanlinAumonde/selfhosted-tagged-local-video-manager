import { Component, computed, inject, signal, ChangeDetectionStrategy } from '@angular/core';
import { RouterLink, RouterLinkActive } from '@angular/router';
import { MatIconModule } from '@angular/material/icon';
import { MatButtonModule } from '@angular/material/button';
import { MatTooltipModule } from '@angular/material/tooltip';
import { PageStateService } from '../../../services/Page-state-service/page-state.service';
import { environment } from '../../../../environments/environment';
import { AuthService } from '../../../services/auth-service/auth.service';

interface NavItem {
  path: string;
  label: string;
  icon: string;
  adminOnly?: boolean;
}

@Component({
  selector: 'app-sidebar',
  imports: [RouterLink, RouterLinkActive, MatIconModule, MatButtonModule, MatTooltipModule],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './sidebar.html'
})
export class Sidebar {
  private stateService = inject(PageStateService);
  private auth = inject(AuthService);

  isExpanded = signal(false);

  private allNavItems: NavItem[] = [
    {
      path: '/home',
      label: 'HomePage',
      icon: 'home',
    },
    {
      path: '/search',
      label: 'Search',
      icon: 'search',
    },
    {
      path: '/file-browser',
      label: 'File Browser',
      icon: 'folder',
      adminOnly: true,
    },
    {
      path: '/management',
      label: 'Management',
      icon: 'settings',
      adminOnly: true,
    },
  ];

  // The pages refuse anyone else too (authGuard); hiding the links just spares the detour.
  navItems = computed(() => this.allNavItems.filter(item => !item.adminOnly || this.auth.isAdmin()));

  onNavItemClick() {
    this.stateService.clearAllTabStates();
  }
  
  scrollTo(position: number) {
    const mainContainer = document.getElementById(environment.containerIds.rootMainContainerId);
    if (mainContainer) {
      mainContainer.scrollTo({ top: position, behavior: 'smooth' });
    }
  }
}
