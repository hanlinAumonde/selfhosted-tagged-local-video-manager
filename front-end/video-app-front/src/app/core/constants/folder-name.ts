/** Characters that would make a folder name address something other than one child. */
export const FOLDER_NAME_SEPARATORS = ['/', '\\'];

/** Mirrors SYSTEM_DIRECTORY_NAMES in the backend's constants; compared in lower case. */
export const SYSTEM_FOLDER_NAMES = [
  'system volume information',
  '$recycle.bin',
  'recycler',
  'lost+found',
  '@eadir',
  '#recycle',
  '.git',
  '.trash',
];
