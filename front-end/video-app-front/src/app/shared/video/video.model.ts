import { BrowsedVideo } from "@core/api/browsing/browsing-api.model";
import { VideoDetail } from "@core/api/catalog/catalog-api.model";

// VideoEditPanel requires: id, name, author, introduction, tags
export type EditableVideo = VideoDetail | BrowsedVideo;

export interface VideoEditPanelData {
  video: EditableVideo;
}

export enum DeleteType {
  Single = 'single',
  Batch = 'batch',
  Directory = 'directory'
}

export interface DeleteCheckPanelData {
  deleteType: DeleteType;
  videoCount?: number;
  videoIds?: Set<string>;
  directoryPath?: string;
}

export type Release = () => void;

export interface ThumbnailSlots {
    /** Resolves once a slot is held; rejects if `signal` aborts while still waiting. */
    acquire(signal: AbortSignal): Promise<Release>;
}
