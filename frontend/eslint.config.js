import js from '@eslint/js';
import tseslint from 'typescript-eslint';
export default [
 { ignores: ['dist/**', 'node_modules/**'] },
 js.configs.recommended,
 ...tseslint.configs.recommended,
 { files: ['src/**/*.{ts,tsx}'], languageOptions: { globals: { window:'readonly', document:'readonly', location:'readonly', history:'readonly', Notification:'readonly', setTimeout:'readonly', clearTimeout:'readonly' } }, rules: { '@typescript-eslint/no-explicit-any':'error' } },
 { files: ['*.js', '*.ts'], languageOptions: { globals: { module:'readonly' } } }
];
