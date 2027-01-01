import { MigrationTaskItem } from '@core/api/migration/migration-api.model';
import { MigrationStatusEnum } from '@core/graphql/generated/graphql';

export interface MigrationSourceVideo {
  id: string;
  name: string;
  size: number;
}

/** One video is a single migration; more than one become a batch. */
export interface MigrationPanelData {
  videos: MigrationSourceVideo[];
  sourceCurrentDir: string;
}

export type MigrationStep = 'select' | 'preflight';

/** What this tab knows about one migration it is following. */
export interface FollowedMigration {
  tasks: Map<string, MigrationTaskItem>;
  completed: Set<string>;
  ended: boolean;
}

export type ConflictStrategy = 'overwrite' | 'rename' | 'skip';

export interface MigrationTaskFilter {
  statusFilter: MigrationStatusEnum[] | null;
  page: number;
  pageSize: number;
  /** Only the tasks of this migration, or null for every task. */
  migrationId: string | null;
}

export interface MigrationStatusDisplay {
  label: string;
  color: string;
  icon: string;
  isTerminal: boolean;
  isActionable: boolean;
};

export interface TaskCategory {
  label: string;
  icon: string;
};


export const MIGRATION_STATUS_MAP: Record<MigrationStatusEnum, MigrationStatusDisplay> = {
  [MigrationStatusEnum.Pending]:        { label: 'Pending',     color: 'text-gray-500',   icon: 'hourglass_empty', isTerminal: false, isActionable: true  },
  [MigrationStatusEnum.Processing]:     { label: 'Processing',     color: 'text-blue-500',   icon: 'file_copy',       isTerminal: false, isActionable: true  },
  [MigrationStatusEnum.Committing]:     { label: 'Committing',   color: 'text-orange-500', icon: 'sync',            isTerminal: false, isActionable: false },
  [MigrationStatusEnum.CleaningUp]: { label: 'Cleaning Up', color: 'text-yellow-500', icon: 'delete_sweep',    isTerminal: false, isActionable: false },
  [MigrationStatusEnum.Completed]:      { label: 'Completed',     color: 'text-green-500',  icon: 'done_all',        isTerminal: true,  isActionable: false },
  [MigrationStatusEnum.Failed]:         { label: 'Failed',       color: 'text-red-500',    icon: 'error',           isTerminal: true,  isActionable: true  },
  [MigrationStatusEnum.Cancelled]:      { label: 'Cancelled',     color: 'text-gray-400',   icon: 'cancel',          isTerminal: true,  isActionable: false },
};

export const ACTIVE_MIGRATION_STATUSES: MigrationStatusEnum[] =
  (Object.keys(MIGRATION_STATUS_MAP) as MigrationStatusEnum[])
    .filter(status => !MIGRATION_STATUS_MAP[status].isTerminal);
