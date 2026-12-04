// The mir theme. `astryx experimental theme editor` wrote this file once and never changes it again.
// The checked settings live in mir.settings.json and the generated mir.settings.ts;
// change them with `astryx experimental theme editor set mir ...`. Add your own changes below: they win over the settings.
import {defineTheme} from '@astryxdesign/core/theme';
import {mirSettings} from './mir.settings';

export const mirTheme = defineTheme({
  extends: mirSettings,
  name: 'mir',
});
