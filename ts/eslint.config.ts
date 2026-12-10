// @ts-check
import eslint from '@eslint/js';
import { defineConfig } from 'eslint10/config';
import tseslint from 'typescript-eslint';

export default defineConfig(
    {
        ignores: ['dist/**', 'build/**', 'node_modules/**'],
    },
    eslint.configs.recommended,
    tseslint.configs.recommended,
    {
        rules: {
            '@typescript-eslint/no-unused-vars': 'warn',
        },
    }
);