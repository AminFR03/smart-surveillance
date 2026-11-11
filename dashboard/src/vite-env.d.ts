/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE?: string;
  /** "cam-01=http://hôte:8101,cam-02=..." ; vide = les 3 caméras sur localhost. */
  readonly VITE_CAMERA_FEEDS?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
