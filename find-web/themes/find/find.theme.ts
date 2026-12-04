// The find theme. `astryx experimental theme editor` wrote this file once and never changes it again.
// The checked settings live in find.settings.json and the generated find.settings.ts;
// change them with `astryx experimental theme editor set find ...`. Add your own changes below: they win over the settings.
import {defineTheme} from '@astryxdesign/core/theme';
import {findSettings} from './find.settings';

export const findTheme = defineTheme({
  extends: findSettings,
  name: 'find',
});
