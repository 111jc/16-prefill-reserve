"""Verify every payload byte against the release manifest and, optionally, a Git commit."""
import argparse
import hashlib
import re
import subprocess
import zipfile
from pathlib import Path, PurePosixPath


def digest(data):
    return hashlib.sha256(data).hexdigest()


def catalog(text):
    output={}
    for line in text.splitlines():
        checksum, rel=line.split("  ",1)
        if not re.fullmatch("[0-9a-f]{64}",checksum) or rel in output:
            raise ValueError("Invalid checksum line: "+rel)
        check_name(rel)
        output[rel]=checksum
    return output


def check_name(name):
    p=PurePosixPath(name)
    if p.is_absolute() or ".." in p.parts or "\\" in name or ":" in name or str(p)!=name:
        raise ValueError("Invalid archive member: "+name)


def verify_zip(path, commit=None, extract=None):
    with zipfile.ZipFile(path) as archive:
        members=[i for i in archive.infolist() if not i.is_dir()]
        manifests=[i.filename for i in members if PurePosixPath(i.filename).name=="SHA256SUMS"]
        if len(manifests)!=1: raise ValueError("Exactly one release manifest is required.")
        manifest=manifests[0]
        prefix=manifest[:-len("SHA256SUMS")]
        files={}
        for item in members:
            check_name(item.filename)
            if not item.filename.startswith(prefix): raise ValueError("Mixed ZIP roots.")
            rel=item.filename[len(prefix):]
            if rel in files or ((item.external_attr >> 16) & 0o170000)==0o120000:
                raise ValueError("Duplicate or symbolic-link member: "+rel)
            files[rel]=item
        expected=catalog(archive.read(manifest).decode("utf-8"))
        if set(files)!=set(expected)|{"SHA256SUMS"}: raise ValueError("Manifest membership mismatch.")
        git_files=None
        if commit:
            tree=subprocess.check_output(["git","ls-tree","-r","-z",commit])
            git_files={}
            for rec in tree.rstrip(b"\0").split(b"\0"):
                head,rel=rec.split(b"\t",1)
                mode,kind,oid=head.split()
                assert kind==b"blob" and mode in (b"100644",b"100755")
                git_files[rel.decode("utf-8")]=oid.decode("ascii")
            if set(files)!=set(git_files): raise ValueError("Git tree membership mismatch.")
        output={}
        if extract:
            extract=extract.resolve()
            extract.mkdir(parents=True,exist_ok=False)
        for rel,item in files.items():
            data=archive.read(item)
            sha=digest(data)
            if rel in expected and sha!=expected[rel]: raise ValueError("SHA-256 mismatch: "+rel)
            if git_files is not None:
                oid=hashlib.sha1(b"blob "+str(len(data)).encode("ascii")+b"\0"+data).hexdigest()
                if oid!=git_files[rel]: raise ValueError("Git blob mismatch: "+rel)
            if extract:
                dest=(extract/rel).resolve()
                if not dest.is_relative_to(extract): raise ValueError(rel)
                dest.parent.mkdir(parents=True,exist_ok=True)
                dest.write_bytes(data)
                assert digest(dest.read_bytes())==sha
            output[rel]=sha
        return output


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("zip",type=Path)
    parser.add_argument("--commit")
    parser.add_argument("--extract",type=Path)
    parser.add_argument("--report",type=Path)
    args=parser.parse_args()
    verified=verify_zip(args.zip,args.commit,args.extract)
    if args.report:
        args.report.write_bytes(("".join(v+"  "+k+"\n" for k,v in sorted(verified.items()))).encode())
    print(f"Verified {len(verified)} unique files including SHA256SUMS; ZIP SHA-256 {digest(args.zip.read_bytes())}.")

