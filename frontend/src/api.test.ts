import {describe, expect, it} from 'vitest';
import {api} from './api';

describe('API origin protection',()=>{
  it('rejects an absolute URL on another origin before sending a request',async()=>{
    await expect(api.get('https://untrusted.example/api/logs/')).rejects.toThrow('Refusing to send credentials to a different origin.');
  });
});
