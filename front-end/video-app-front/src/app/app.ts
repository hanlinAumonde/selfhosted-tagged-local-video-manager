import { Component, computed, inject, ChangeDetectionStrategy } from '@angular/core';
import { ActivatedRoute, NavigationEnd, Router, RouterOutlet } from '@angular/router';
import { Sidebar } from '@layout/sidebar/sidebar';
import { Header } from '@layout/header/header';
import { toSignal } from '@angular/core/rxjs-interop';
import { filter, map } from 'rxjs';
import { ROOT_MAIN_CONTAINER_ID } from '@core/constants/dom-ids';
import { ToastDisplayer } from "@shared/ui/toast-displayer/toast-displayer";
import { MatIconModule } from '@angular/material/icon';

@Component({
  selector: 'app-root',
  imports: [RouterOutlet, Sidebar, Header, ToastDisplayer, MatIconModule],
  changeDetection: ChangeDetectionStrategy.Eager,
  templateUrl: './app.html'
})
export class App {
  private router = inject(Router);
  private activatedRoute = inject(ActivatedRoute);

  rootMainContainerId = ROOT_MAIN_CONTAINER_ID;

  /** The data of the page the router is on, its innermost route. */
  private pageData = toSignal(
    this.router.events.pipe(
      filter(event => event instanceof NavigationEnd),
      map(() => {
        let route = this.activatedRoute;
        while (route.firstChild) {
          route = route.firstChild;
        }
        return route.snapshot.data;
      })
    ),
  );

  /*
    The sidebar and the header frame every page but those drawn on their own (the login
    page). Until the first navigation ends the page is unknown, so they stay hidden rather
    than flash up on the login page.
  */
  framed = computed(() => {
    const data = this.pageData();
    return !!data && !data['bare'];
  });

  headerTitle = computed(() => {
    const data = this.pageData();
    if (!data) return 'Loading...';
    return data['video'] ? 'Video Player' : (data['headerTitle'] ?? 'Loading...');
  });
}