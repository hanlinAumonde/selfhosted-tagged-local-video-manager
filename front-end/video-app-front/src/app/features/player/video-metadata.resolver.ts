import { 
    ActivatedRouteSnapshot, 
    RedirectCommand, 
    ResolveFn, 
    Router, 
    RouterStateSnapshot 
} from "@angular/router";
import { ResultState } from '@core/graphql/result-state';
import { VideoDetail } from '@core/api/catalog/catalog-api.model';
import { inject } from "@angular/core";
import { APP_PATHS } from '@core/constants/app-paths';
import { of, switchMap, filter } from "rxjs";
import { CatalogApiService } from '@core/api/catalog/catalog-api.service';
import { ToastService } from "@core/toast/toast.service";
import { ToastType } from "@core/toast/toast.model";

export const videoMetadataResolver: ResolveFn<ResultState<VideoDetail | null> | RedirectCommand> = (
    route: ActivatedRouteSnapshot,
    state: RouterStateSnapshot
) => {
    const catalogApi = inject(CatalogApiService);
    const router = inject(Router);
    const toastService = inject(ToastService);

    const videoId = route.paramMap.get('id') ?? '';
    if(!videoId){
        toastService.emitNewToast('Null video ID', ToastType.Error);
        return new RedirectCommand(router.parseUrl(APP_PATHS.home));
    }
    return catalogApi.getVideoByIdQuery(videoId).pipe(
        filter(result => !result.loading),
        switchMap(result => {
            if (result.error) {
                toastService.emitNewToast(
                    `Failed to resolve video metadata: ${result.error}`,
                    ToastType.Error
                );
                return of(new RedirectCommand(router.parseUrl(APP_PATHS.home)));
            }
            return of(result);
        })
    )
}