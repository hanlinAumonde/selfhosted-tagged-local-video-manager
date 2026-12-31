import { VideoFilters } from "@core/api/catalog/catalog-api.model";

export interface ValidationResult {
  valid: boolean;
  error?: string;
}

export const WHOLE_LIBRARY: VideoFilters = { tags: [], author: '', title: '' };
