import release from '../../version.json';

/** The release, read from version.json at the root of the repository, the one place that states it. */
export const VERSION:string=release.version;
export const STAGE:string=release.stage;
/** The release as the site shows it: "v0.1.0 beta". */
export const RELEASE=`v${VERSION} ${STAGE}`;
