import { Injectable, signal } from '@angular/core';
import { environment } from '../../../environments/environment';
import { Toast, ToastType } from '../../shared/models/toast.model';

@Injectable({
  providedIn: 'root',
})
export class ToastService {
  private counter = 0;
  private errorMutes = 0;

  private _toasts = signal<Toast[]>([]);
  toasts = this._toasts.asReadonly();

  emitNewToast(message: string, type: ToastType) {
    if (type === ToastType.Error && this.errorMutes > 0) return;
    const id = ++this.counter;

    const updateFn = this._toasts.update;

    updateFn(list => {
      const newList = [...list, { id, message, type }];
      // when exceeding max toasts, remove the oldest one
      if (newList.length > environment.ERROR_TOAST_SETTINGS.MAX_TOASTS) {
        const oldest = newList.find(t => !t.removing);
        if (oldest) {
          oldest.removing = true;
          setTimeout(() => this.removeToast(oldest.id), environment.ERROR_TOAST_SETTINGS.EXIT_ANIMATION_MS);
        }
      }
      return newList;
    });

    // close automatically after a delay
    setTimeout(() => this.dismiss(id), environment.ERROR_TOAST_SETTINGS.AUTO_DISMISS_MS);
  }

  /*
    While the app leaves for the login page, every request failing for want of a session
    would report it; muting here spares each component its own check.
  */
  async muteErrorsUntil(done: Promise<unknown>): Promise<void> {
    this.errorMutes++;
    try {
      await done;
    } finally {
      this.errorMutes--;
    }
  }

  dismiss(id: number) {
    const updateFn = this._toasts.update;
    // marked as removing to trigger exit animation
    updateFn(list =>
      list.map(t => (t.id === id ? { ...t, removing: true } : t))
    );
    // remove after animation ends
    setTimeout(() => this.removeToast(id), environment.ERROR_TOAST_SETTINGS.EXIT_ANIMATION_MS);
  }

  private removeToast(id: number) {
    const updateFn = this._toasts.update;
    updateFn(list => list.filter(t => t.id !== id));
  }

  public clearAllToasts() {
    this._toasts().forEach(t => {
      this.removeToast(t.id);
    });
  }
}
