export const environment = {
    production: false,
    // Same origin as in production: ng serve proxies these paths to the backend
    // (proxy.conf.json), so the session cookie behaves exactly as behind nginx.
    backend_api: "",
    backend_ws_api: `ws://${window.location.host}`,
    video_stream_api: "/video/stream/",
    homepage_api: "/home",
    loginpage_api: "/login",
    videosearch_api: "/search/videos",
    authorsearch_api: "/search/authors",
    authorpage_api: "/author",
    management_api: "/management",
    videopage_api: "/video",
    videopage_thumbnail_api: "/video/thumbnail",
    pageListSize: 5,
    refreshKey: "_refresh_key",
    scrollKey: "_scroll_position",
    videoUpdateChannel: "video-updates",
    authChannel: "video-app-auth",
    VIEW_MODE_STORAGE_KEY: "file-browser-view-mode",
    PICK_TAGS_STORAGE_PREFIX: 'homepage-pick-tags:',
    containerIds: {
        rootMainContainerId: "root-main-container"
    },
    visibleTagsCountInManagement: 3,
    RANDOM_PICKS_BATCH_SIZE: 10,
    VALIDATION_RULES:{
        NAME_MAX_LENGTH: 200,
        AUTHOR_MAX_LENGTH: 50,
        INTRODUCTION_MAX_LENGTH: 2000,
        TAG_MAX_LENGTH: 30,
        MAX_TAGS_COUNT: 50,
        PAGE_NUMBER_MIN: 1,
        PAGE_NUMBER_MAX: 10000,
        SERIES_NAME_MAX_LENGTH: 100,
        // Mirrors validation.username_* / password_* in the backend's config.yaml.
        USERNAME_MIN_LENGTH: 3,
        USERNAME_MAX_LENGTH: 32,
        PASSWORD_MIN_LENGTH: 8,
        PASSWORD_MAX_LENGTH: 128,
    },
    ERROR_TOAST_SETTINGS: {
        MAX_TOASTS: 4,
        AUTO_DISMISS_MS: 10000,
        EXIT_ANIMATION_MS: 300,
    }
} as const;
