import { describe, expect, test } from 'vitest'
import {
  EntryInfo,
  FileNotFoundError,
  Filesystem,
  FileType,
  SandboxPath,
  WriteInfo,
} from '../../../src'

class FakeFilesystem {
  files = new Map<string, Uint8Array>()
  dirs = new Set<string>(['/', '/home', '/home/user'])
  symlinks = new Map<string, string>()

  async read(
    path: string,
    opts?: { format?: 'text' | 'bytes' }
  ): Promise<string | Uint8Array> {
    const target = this.symlinks.get(path) ?? path
    const data = this.files.get(target)
    if (!data) throw new FileNotFoundError(`File not found: ${path}`)
    return opts?.format === 'bytes'
      ? new Uint8Array(data)
      : new TextDecoder().decode(data)
  }

  async write(path: string, data: string | ArrayBuffer): Promise<WriteInfo> {
    await this.makeDir(path.slice(0, path.lastIndexOf('/')) || '/')
    this.files.set(
      path,
      typeof data === 'string'
        ? new TextEncoder().encode(data)
        : new Uint8Array(data)
    )
    return { name: path.split('/').pop() || '', type: FileType.FILE, path }
  }

  async exists(path: string): Promise<boolean> {
    return (
      this.files.has(path) || this.dirs.has(path) || this.symlinks.has(path)
    )
  }

  async getInfo(path: string): Promise<EntryInfo> {
    const name = path.split('/').pop() || '/'
    const base = {
      name,
      path,
      size: 0,
      mode: 0o755,
      permissions: 'rwxr-xr-x',
      owner: 'user',
      group: 'user',
      modifiedTime: new Date(),
    }
    if (this.symlinks.has(path)) {
      const target = this.symlinks.get(path)!
      return {
        ...base,
        type: FileType.SYMLINK,
        symlinkTarget: target,
        symlinkTargetType: this.dirs.has(target) ? FileType.DIR : FileType.FILE,
      }
    }
    if (this.dirs.has(path)) return { ...base, type: FileType.DIR }
    if (this.files.has(path)) return { ...base, type: FileType.FILE }
    throw new FileNotFoundError(`Not found: ${path}`)
  }

  async list(path: string): Promise<EntryInfo[]> {
    const prefix = path === '/' ? '/' : `${path}/`
    const all = [
      ...this.dirs,
      ...this.files.keys(),
      ...this.symlinks.keys(),
    ].sort()
    const out: EntryInfo[] = []
    for (const p of all) {
      if (p.startsWith(prefix) && !p.slice(prefix.length).includes('/')) {
        out.push(await this.getInfo(p))
      }
    }
    return out
  }

  async makeDir(path: string): Promise<boolean> {
    if (this.dirs.has(path)) return false
    let cur = ''
    for (const part of path.split('/').filter(Boolean)) {
      cur += `/${part}`
      this.dirs.add(cur)
    }
    return true
  }

  async remove(path: string): Promise<void> {
    if (this.files.delete(path) || this.symlinks.delete(path)) return
    if (this.dirs.delete(path)) return
    throw new FileNotFoundError(`Not found: ${path}`)
  }

  async rename(oldPath: string, newPath: string): Promise<EntryInfo> {
    this.files.set(newPath, this.files.get(oldPath)!)
    this.files.delete(oldPath)
    return this.getInfo(newPath)
  }
}

describe('SandboxPath', () => {
  test('pure path operations', () => {
    const fs = new FakeFilesystem() as unknown as Filesystem
    const p = new SandboxPath('/home/user/project/main.ts', fs)

    expect(p.name).toBe('main.ts')
    expect(p.stem).toBe('main')
    expect(p.suffix).toBe('.ts')
    expect(p.parent.asPosix()).toBe('/home/user/project')
    expect(p.parts).toEqual(['/', 'home', 'user', 'project', 'main.ts'])
    expect(p.isAbsolute()).toBe(true)
    expect(p.withName('index.js').asPosix()).toBe('/home/user/project/index.js')
    expect(p.withSuffix('.mts').asPosix()).toBe('/home/user/project/main.mts')
  })

  test('file operations, unlink dir rejection, and user propagation', async () => {
    const fake = new FakeFilesystem()
    const fs = fake as unknown as Filesystem
    const userDir = new SandboxPath('/home/user', fs, 'user')

    const file = userDir.join('hello.txt')
    await file.writeText('hello')
    expect(await file.isFile()).toBe(true)
    expect(await file.readText()).toBe('hello')

    const proj = userDir.join('project')
    await proj.mkdir({ parents: true })
    await expect(proj.unlink()).rejects.toThrow(/Is a directory/)

    fake.symlinks.set('/home/user/dir_link', '/home/user/project')
    await userDir.join('dir_link').unlink()
    expect(await proj.exists()).toBe(true)

    const children = await userDir.iterdir({ user: 'root' })
    expect((children[0] as unknown as { user?: string }).user).toBe('root')

    const moved = await file.rename('/home/user/moved.txt', { user: 'root' })
    expect((moved as unknown as { user?: string }).user).toBe('root')
    await moved.unlink()
    await proj.rmdir()
  })
})
