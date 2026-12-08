import { execFileSync } from 'node:child_process';
import { readdir } from 'node:fs/promises';

const scripts = (await readdir('public')).filter((name) =>
  name.endsWith('.js')
);
for (const name of scripts) {
  execFileSync(process.execPath, ['--check', 'public/' + name], {
    stdio: 'inherit',
  });
}
console.log(`JavaScript syntax passed for ${scripts.length} public scripts.`);
