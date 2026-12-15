import { HttpErrorResponse, HttpHandler, HttpInterceptor, HttpRequest, HttpStatusCode } from "@angular/common/http";
import { inject, Injectable } from "@angular/core";
import { API_PATHS } from '@core/constants/api-paths';
import { catchError } from "rxjs";
import { ToastService } from "@core/toast/toast.service";
import { AuthService } from "@core/auth/auth.service";
import { ToastType } from "@core/toast/toast.model";

@Injectable({
  providedIn: "root",
})
export class ImageRequestInterceptor implements HttpInterceptor {
    private toastService = inject(ToastService);
    private auth = inject(AuthService);

    intercept(req: HttpRequest<any>, next: HttpHandler) {
        return next.handle(req).pipe(
            catchError((error) => {
                // Streams never pass through here: the <video> element loads them itself.
                if(req.url.includes(API_PATHS.videoThumbnail)) {
                    if (error instanceof HttpErrorResponse && error.status === HttpStatusCode.Unauthorized) {
                        void this.auth.redirectToLogin();
                    } else {
                        this.toastService.emitNewToast(
                            `Failed to load video thumbnail image or video duration - video_id: ${req.params.get('video_id')}`,
                            ToastType.Error
                        );
                    }
                }
                throw error;
            })
        );
    }
}
