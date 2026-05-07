// Conventional Commits configuration.
//
// Allowed types match the project's commit history:
//   feat, fix, chore, docs, refactor, test, perf, ci, build, style, revert
//
// Length budget mirrors GitHub's display: header ≤ 100 chars (truncates
// after that), body wrapped at 100. Body and footer are optional but
// recommended for non-trivial commits — see Phase 2/3 commit examples in
// `git log`.

module.exports = {
  extends: ['@commitlint/config-conventional'],
  rules: {
    'type-enum': [
      2,
      'always',
      ['feat', 'fix', 'chore', 'docs', 'refactor', 'test', 'perf', 'ci', 'build', 'style', 'revert'],
    ],
    'header-max-length': [2, 'always', 100],
    'body-max-line-length': [1, 'always', 100],
    'subject-case': [
      2,
      'never',
      ['sentence-case', 'start-case', 'pascal-case', 'upper-case'],
    ],
  },
};
