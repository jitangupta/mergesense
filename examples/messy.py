import time

def process(data, path):
    r = []
    for d in data:
        if d:
            if d.get("active"):
                if d.get("score") is not None:
                    if d["score"] > 0:
                        x = d["score"] * 3600
                        try:
                            r.append({"id": d["id"], "v": x, "ts": time.time() + 86400})
                        except:
                            pass
    f = open(path, "w")
    f.write(str(r))
    f.close()
    return r
