# wget-resume

`wget-resume.sh` downloads a file with `wget` and starts it again when it stalls.

```sh
wget-resume.sh <url> [output]
```

- **Stall**: the file has not grown for about 30 s, as when a server keeps the connection open but stops sending.
- **Resume**: `wget` starts again and continues from the bytes already on disk.
