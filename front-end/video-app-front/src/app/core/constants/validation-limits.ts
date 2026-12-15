/** Mirrors validation.* in the backend's config.yaml; the backend still refuses what exceeds them. */
export const VALIDATION_LIMITS = {
  NAME_MAX_LENGTH: 200,
  AUTHOR_MAX_LENGTH: 50,
  INTRODUCTION_MAX_LENGTH: 2000,
  TAG_MAX_LENGTH: 30,
  MAX_TAGS_COUNT: 50,
  PAGE_NUMBER_MAX: 10000,
  SERIES_NAME_MAX_LENGTH: 100,
  USERNAME_MIN_LENGTH: 3,
  USERNAME_MAX_LENGTH: 32,
  PASSWORD_MIN_LENGTH: 8,
  PASSWORD_MAX_LENGTH: 128,
} as const;
