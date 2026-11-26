import type { CodegenConfig } from '@graphql-codegen/cli';
const config: CodegenConfig = {
  // The backend itself, not the app's (same-origin) environment: codegen runs in Node,
  // outside any page. Introspection needs no login.
  schema: "http://localhost:12000/graphql",

  documents: ['src/**/*.graphql.ts'],

  generates: {
    './src/app/core/graphql/generated/graphql.ts': {
      plugins: [
        'typescript', 
        'typescript-operations', 
        'typescript-apollo-angular', // generate Apollo Angular service
      ],
      config: {
        withHooks: false,
        withComponent: false,
        withHOC: false,
        addExplicitOverride: true,
        documentMode: 'documentNode',
        scalars: {
          BigInt: 'string',
        },
      },
    },
  },
};

export default config;
