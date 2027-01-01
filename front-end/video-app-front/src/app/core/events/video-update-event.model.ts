export enum VideoUpdateType {
  Updated = 'updated',
  Deleted = 'deleted',
  Migrated = 'migrated',
}

export interface VideoUpdateEvent {
  type: VideoUpdateType;
  videoIds: string[];
  /** Series whose members or order changed: that reaches videos the event does not name. */
  seriesNames?: string[];
  directoryPath?: string;
  targetDirectoryPath?: string;
}