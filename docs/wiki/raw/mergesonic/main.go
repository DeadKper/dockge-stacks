// mergesonic: single Subsonic endpoint fanning out to navidrome + two octo-fiesta
// instances (Deezer / YouTubeMusic). Design: /tmp/pi/00618c976bf1fe330c0c6b3ddc00cbdd/plans/2026-12-18-music-jam-plan.md Task 8.
package main

import (
	"context"
	"encoding/json"
	"fmt"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"regexp"
	"strings"
	"time"
)

var (
	navURL     = envOr("UPSTREAM_NAV", "http://navidrome:4533")
	dzURL      = envOr("UPSTREAM_DZ", "http://fiesta-dz:3000")
	ytURL      = envOr("UPSTREAM_YT", "http://fiesta-yt:3000")
	listenAddr = envOr("LISTEN", ":3015")

	reDeezer = regexp.MustCompile(`^ext-deezer-`)
	reYT     = regexp.MustCompile(`^ext-(?:youtubemusic|yt)-`)
	// methods whose single id param routes by prefix
	idMethods = map[string]bool{
		"stream": true, "download": true, "getcoverart": true, "getsong": true,
		"getalbum": true, "getartist": true, "getmusicdirectory": true,
		"getalbuminfo": true, "getalbuminfo2": true, "getartistinfo": true,
		"getartistinfo2": true, "getsimilarsongs": true, "getsimilarsongs2": true,
		"gettopsongs": true, "getlyricsbysongid": true, "setrating": true,
		"scrobble": true, "getvideos": true,
	}
	// multi-ID list methods: split per-ID and fan to correct upstream
	listMethods = map[string]bool{"star": true, "unstar": true}
)

func envOr(k, d string) string {
	if v := os.Getenv(k); v != "" {
		return v
	}
	return d
}

func main() {
	nav := mustParse(navURL)
	dz := mustParse(dzURL)
	yt := mustParse(ytURL)
	proxies := map[string]*httputil.ReverseProxy{
		"nav": newProxy(nav), "dz": newProxy(dz), "yt": newProxy(yt),
	}
	mux := http.NewServeMux()
	mux.HandleFunc("/rest/", func(w http.ResponseWriter, r *http.Request) {
		handleRest(w, r, proxies)
	})
	// everything outside /rest (ping page, /app, statics): navidrome
	mux.Handle("/", proxies["nav"])
	log.Printf("mergesonic listening on %s (nav=%s dz=%s yt=%s)", listenAddr, navURL, dzURL, ytURL)
	log.Fatal(http.ListenAndServe(listenAddr, mux))
}

func mustParse(raw string) *url.URL {
	u, err := url.Parse(raw)
	if err != nil {
		log.Fatalf("bad upstream %q: %v", raw, err)
	}
	return u
}

func newProxy(target *url.URL) *httputil.ReverseProxy {
	rp := httputil.NewSingleHostReverseProxy(target)
	orig := rp.Director
	rp.Director = func(req *http.Request) {
		orig(req)
		req.Host = req.URL.Host
	}
	// never buffer bodies: Range/206 passthrough for stream/download
	rp.FlushInterval = -1
	return rp
}

func upstreamFor(id string) string {
	switch {
	case reDeezer.MatchString(id):
		return "dz"
	case reYT.MatchString(id):
		return "yt"
	default:
		return "nav"
	}
}

func handleRest(w http.ResponseWriter, r *http.Request, proxies map[string]*httputil.ReverseProxy) {
	q := r.URL.Query()
	method := strings.ToLower(strings.TrimPrefix(r.URL.Path, "/rest/"))

	// search3 (+ legacy search/search2): fan out to all three, merge JSON.
	// f=xml or absent f: single-upstream (navidrome) passthrough.
	if method == "search3" || method == "search" || method == "search2" {
		f := strings.ToLower(q.Get("f"))
		if f != "json" {
			proxies["nav"].ServeHTTP(w, r)
			return
		}
		mergeSearch(w, r, proxies, method)
		return
	}

	// multi-ID list methods: split per-ID across upstreams.
	if listMethods[method] {
		handleListMethod(w, r, proxies)
		return
	}

	// playlist mutations carry songId lists; route whole call by songId prefix,
	// falling back to navidrome when IDs are local/absent.
	if method == "createplaylist" || method == "updateplaylist" {
		if route := playlistRoute(q); route != "" {
			proxies[route].ServeHTTP(w, r)
			return
		}
		proxies["nav"].ServeHTTP(w, r)
		return
	}

	// queue state pinned to navidrome (plan 8.2)
	if method == "saveplayqueue" || method == "getplayqueue" {
		proxies["nav"].ServeHTTP(w, r)
		return
	}

	// single-ID methods route by prefix
	if idMethods[method] {
		id := first(q, "id", "songId", "artistId", "albumId", "name")
		proxies[upstreamFor(id)].ServeHTTP(w, r)
		return
	}

	// everything else (getUser, getPlaylists, getStarred2, getScanStatus, ...):
	// navidrome is the single source of truth.
	proxies["nav"].ServeHTTP(w, r)
}

func first(q url.Values, keys ...string) string {
	for _, k := range keys {
		if v := q.Get(k); v != "" {
			return v
		}
	}
	return ""
}

func playlistRoute(q url.Values) string {
	// any provider-prefixed songId => its upstream; mixed lists unsupported by
	// subsonic createPlaylist/updatePlaylist in practice; first prefix wins.
	for _, key := range []string{"songId", "songIdToAdd"} {
		for _, id := range q[key] {
			if reDeezer.MatchString(id) {
				return "dz"
			}
			if reYT.MatchString(id) {
				return "yt"
			}
		}
	}
	return ""
}

// handleListMethod splits star/unstar id/albumId/artistId lists per upstream,
// issues one upstream request per prefix that has IDs, and forwards the others'
// params. First non-error upstream response is relayed.
func handleListMethod(w http.ResponseWriter, r *http.Request, proxies map[string]*httputil.ReverseProxy) {
	q := r.URL.Query()
	buckets := map[string][]string{"id": nil, "albumId": nil, "artistId": nil}
	byUpstream := map[string]url.Values{}
	for key := range buckets {
		for _, raw := range q[key] {
			up := upstreamFor(raw)
			vals, ok := byUpstream[up]
			if !ok {
				vals = url.Values{}
				for k, vv := range q {
					if _, isList := buckets[k]; !isList {
						vals[k] = vv
					}
				}
				byUpstream[up] = vals
			}
			vals.Add(key, raw)
		}
	}
	var lastUp string
	for up, vals := range byUpstream {
		req := r.Clone(r.Context())
		req.URL.RawQuery = vals.Encode()
		rec := recordResponse(proxies[up], req)
		if rec.status < 500 {
			relay(w, rec)
			return
		}
		lastUp = up
	}
	// all upstreams errored: relay the last failure
	if lastUp != "" {
		relay(w, recordResponse(proxies[lastUp], r))
		return
	}
	http.Error(w, "no ids to route", http.StatusBadRequest)
}

type recordedResp struct {
	status int
	header http.Header
	body   []byte
}

// recordResponse runs the upstream request through the reverse proxy into a
// buffer. httputil.ReverseProxy needs a ResponseWriter, so we build one.
func recordResponse(p *httputil.ReverseProxy, req *http.Request) *recordedResp {
	rec := newBufferRecorder()
	p.ServeHTTP(rec, req)
	return rec.asRecorded()
}

type bufferRecorder struct {
	code   int
	header http.Header
	buf    []byte
}

func newBufferRecorder() *bufferRecorder { return &bufferRecorder{code: 200, header: http.Header{}} }

func (b *bufferRecorder) Header() http.Header { return b.header }
func (b *bufferRecorder) WriteHeader(code int) {
	if b.code == 200 {
		b.code = code
	}
}
func (b *bufferRecorder) Write(p []byte) (int, error) {
	b.buf = append(b.buf, p...)
	return len(p), nil
}
func (b *bufferRecorder) asRecorded() *recordedResp {
	return &recordedResp{status: b.code, header: b.header, body: b.buf}
}

func relay(w http.ResponseWriter, rec *recordedResp) {
	for k, vv := range rec.header {
		for _, v := range vv {
			w.Header().Add(k, v)
		}
	}
	w.WriteHeader(rec.status)
	w.Write(rec.body)
}

func mergeSearch(w http.ResponseWriter, r *http.Request, proxies map[string]*httputil.ReverseProxy, method string) {
	ctx, cancel := context.WithTimeout(r.Context(), 10*time.Second)
	defer cancel()

	type result struct {
		name string
		body []byte
		err  error
	}
	upstreams := []string{"nav", "dz", "yt"}
	ch := make(chan result, len(upstreams))
	for _, up := range upstreams {
		go func(up string) {
			req := r.Clone(ctx)
			body, status, err := fetchBody(proxies[up], req)
			if err != nil || status >= 500 || status == 0 {
				ch <- result{up, nil, fmt.Errorf("%s: status=%d err=%v", up, status, err)}
				return
			}
			ch <- result{up, body, nil}
		}(up)
	}

	bodies := map[string][]byte{}
	var failures []string
	for range upstreams {
		res := <-ch
		if res.err != nil {
			failures = append(failures, res.err.Error())
			continue
		}
		bodies[res.name] = res.body
	}
	navBody, ok := bodies["nav"]
	if !ok {
		// navidrome is mandatory for the envelope
		log.Printf("merge: navidrome failed, failures=%v", failures)
		http.Error(w, "navidrome unavailable", http.StatusBadGateway)
		return
	}

	var env map[string]json.RawMessage
	if err := json.Unmarshal(navBody, &env); err != nil {
		w.Write(navBody)
		return
	}
	sr, ok := env["subsonic-response"]
	if !ok {
		w.Write(navBody)
		return
	}
	var inner map[string]json.RawMessage
	if err := json.Unmarshal(sr, &inner); err != nil {
		w.Write(navBody)
		return
	}
	srNode, ok := inner["searchResult3"]
	if !ok {
		// no search node (e.g. error) — passthrough
		w.Write(navBody)
		return
	}
	var navSearch map[string]json.RawMessage
	if err := json.Unmarshal(srNode, &navSearch); err != nil {
		w.Write(navBody)
		return
	}

	const cap = 50
	// result lists merge: local first, then deezer, then yt, capped per plan 8.3
	for _, listKey := range []string{"song", "album", "artist"} {
		var merged []json.RawMessage
		for _, up := range []string{"nav", "dz", "yt"} {
			body, present := bodies[up]
			if !present {
				continue
			}
			items, err := searchList(body, method, listKey)
			if err != nil {
				log.Printf("merge: %s %s: %v", up, listKey, err)
				continue
			}
			merged = append(merged, items...)
			if len(merged) >= cap {
				break
			}
		}
		if len(merged) > cap {
			merged = merged[:cap]
		}
		if merged == nil {
			merged = []json.RawMessage{}
		}
		enc, err := json.Marshal(merged)
		if err != nil {
			continue
		}
		navSearch[listKey] = enc
	}
	inner["searchResult3"], _ = json.Marshal(navSearch)
	env["subsonic-response"], _ = json.Marshal(inner)
	w.Header().Set("Content-Type", "application/json")
	json.NewEncoder(w).Encode(env)
}

// searchList extracts the list under subsonic-response.<method>.<listKey>,
// normalizing navidrome's nested searchResult3 shape when needed.
func searchList(body []byte, method, listKey string) ([]json.RawMessage, error) {
	var env map[string]json.RawMessage
	if err := json.Unmarshal(body, &env); err != nil {
		return nil, err
	}
	sr, ok := env["subsonic-response"]
	if !ok {
		return nil, fmt.Errorf("no envelope")
	}
	var inner map[string]json.RawMessage
	if err := json.Unmarshal(sr, &inner); err != nil {
		return nil, err
	}
	node, ok := inner["searchResult3"]
	if !ok {
		return nil, nil // no results from this upstream
	}
	var nodeMap map[string]json.RawMessage
	if err := json.Unmarshal(node, &nodeMap); err != nil {
		return nil, err
	}
	raw, ok := nodeMap[listKey]
	if !ok {
		return nil, nil
	}
	var items []json.RawMessage
	if err := json.Unmarshal(raw, &items); err != nil {
		// single object instead of array
		items = []json.RawMessage{raw}
	}
	return items, nil
}

func fetchBody(p *httputil.ReverseProxy, req *http.Request) ([]byte, int, error) {
	rec := newBufferRecorder()
	done := make(chan struct{})
	go func() {
		p.ServeHTTP(rec, req)
		close(done)
	}()
	select {
	case <-done:
		return rec.buf, rec.code, nil
	case <-req.Context().Done():
		return nil, 0, req.Context().Err()
	}
}

