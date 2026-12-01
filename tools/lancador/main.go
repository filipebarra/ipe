// Lançador do pacote de casos do Ipê (0.100.56; rede e palavra-chave na 0.100.146): serve a pasta onde ele está e abre o
// navegador. O navegador não abre o visualizador completo direto do disco (file://), por isso este servidorzinho.
//
// Dois modos:
//   - só neste computador (padrão): http://127.0.0.1:<porta>/ — nada sai daqui;
//   - na rede (casos/servir.json com "rede": true, ou -rede): qualquer um da mesma rede (intranet) abre pelo endereço
//     que a janela mostra. Sem nada, o acesso é livre; com "palavra_sha256" (ou -palavra), pede uma palavra-chave.
//
// Nada é instalado. Fechar a janela termina.
//
// Compilar (o release faz isso para cada sistema):
//
//	GOOS=windows GOARCH=amd64 go build -trimpath -ldflags "-s -w" -o ipe-casos-windows-amd64.exe
package main

import (
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/hex"
	"encoding/json"
	"flag"
	"fmt"
	"net"
	"net/http"
	"os"
	"os/exec"
	"path/filepath"
	"runtime"
	"strings"
	"sync"
	"time"
)

// Config é o casos/servir.json que o Ipê grava ao montar o pacote.
type Config struct {
	Rede          bool   `json:"rede"`
	Porta         int    `json:"porta"`
	PalavraSha256 string `json:"palavra_sha256"`
	Sal           string `json:"sal"`
}

func pasta() string {
	if len(flag.Args()) > 0 {
		return flag.Args()[0]
	}
	exe, err := os.Executable()
	if err != nil {
		return "."
	}
	if r, err := filepath.EvalSymlinks(exe); err == nil {
		exe = r
	}
	return filepath.Dir(exe)
}

func abrir(url string) error {
	switch runtime.GOOS {
	case "windows":
		return exec.Command("rundll32", "url.dll,FileProtocolHandler", url).Start()
	case "darwin":
		return exec.Command("open", url).Start()
	default:
		return exec.Command("xdg-open", url).Start()
	}
}

type semCache struct{ h http.Handler }

func (s semCache) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	if strings.HasSuffix(r.URL.Path, "/servir.json") { // a palavra-chave (já em hash) não sai pela rede
		http.NotFound(w, r)
		return
	}
	w.Header().Set("Cache-Control", "no-cache")
	if strings.HasSuffix(r.URL.Path, ".wasm") {
		w.Header().Set("Content-Type", "application/wasm")
	}
	s.h.ServeHTTP(w, r)
}

func lerConfig(raiz string) Config {
	var c Config
	b, err := os.ReadFile(filepath.Join(raiz, "casos", "servir.json"))
	if err == nil {
		_ = json.Unmarshal(b, &c)
	}
	return c
}

func hashDaPalavra(sal, palavra string) string {
	h := sha256.Sum256([]byte(sal + palavra))
	return hex.EncodeToString(h[:])
}

// porteiro pede a palavra-chave antes de entregar qualquer arquivo. A senha certa vira um cookie de sessão (HMAC com
// um segredo novo a cada execução); 5 erros do mesmo endereço bloqueiam por 10 minutos.
type porteiro struct {
	prox    http.Handler
	sal     string
	hash    string
	segredo []byte
	mu      sync.Mutex
	erros   map[string][]time.Time
}

func (p *porteiro) cookieValido(r *http.Request) bool {
	c, err := r.Cookie("ipecaso")
	if err != nil {
		return false
	}
	m := hmac.New(sha256.New, p.segredo)
	m.Write([]byte("ok"))
	return subtle.ConstantTimeCompare([]byte(c.Value), []byte(hex.EncodeToString(m.Sum(nil)))) == 1
}

func (p *porteiro) bloqueado(ip string) bool {
	p.mu.Lock()
	defer p.mu.Unlock()
	agora := time.Now()
	var vivos []time.Time
	for _, t := range p.erros[ip] {
		if agora.Sub(t) < 10*time.Minute {
			vivos = append(vivos, t)
		}
	}
	p.erros[ip] = vivos
	return len(vivos) >= 5
}

func (p *porteiro) errou(ip string) {
	p.mu.Lock()
	p.erros[ip] = append(p.erros[ip], time.Now())
	p.mu.Unlock()
}

const paginaEntrar = `<!doctype html><html lang="pt"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Ipê — casos</title><style>
body{font-family:system-ui,sans-serif;background:#16181d;color:#e8e8ea;display:flex;min-height:100vh;align-items:center;justify-content:center;margin:0}
form{background:#20232a;padding:28px 30px;border-radius:12px;max-width:340px;width:calc(100%% - 40px);box-shadow:0 6px 30px #0008}
h1{font-size:19px;margin:0 0 6px}p{margin:0 0 16px;color:#a9adb8;font-size:14px}
input{width:100%%;box-sizing:border-box;padding:10px;border-radius:7px;border:1px solid #444a57;background:#14161a;color:#fff;font-size:16px}
button{margin-top:12px;width:100%%;padding:10px;border:0;border-radius:7px;background:#e8b923;color:#222;font-size:16px;font-weight:600;cursor:pointer}
.e{color:#ff8a80;margin-top:10px;font-size:14px;min-height:18px}</style></head><body>
<form method="post" action="/__entrar"><h1>Ipê — casos</h1>
<p>Palavra-chave / Keyword / Palabra clave</p>
<input type="password" name="palavra" autofocus autocomplete="off"><button type="submit">Entrar / Enter / Entrar</button>
<div class="e">%s</div></form></body></html>`

func (p *porteiro) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	ip, _, _ := net.SplitHostPort(r.RemoteAddr)
	if r.URL.Path == "/__entrar" && r.Method == http.MethodPost {
		if p.bloqueado(ip) {
			w.Header().Set("Content-Type", "text/html; charset=utf-8")
			w.WriteHeader(http.StatusTooManyRequests)
			fmt.Fprintf(w, paginaEntrar, "Muitas tentativas. Espere 10 minutos. / Too many tries. Wait 10 minutes.")
			return
		}
		_ = r.ParseForm()
		h := hashDaPalavra(p.sal, r.PostForm.Get("palavra"))
		if subtle.ConstantTimeCompare([]byte(h), []byte(p.hash)) == 1 {
			m := hmac.New(sha256.New, p.segredo)
			m.Write([]byte("ok"))
			http.SetCookie(w, &http.Cookie{Name: "ipecaso", Value: hex.EncodeToString(m.Sum(nil)), Path: "/",
				HttpOnly: true, SameSite: http.SameSiteLaxMode})
			http.Redirect(w, r, "/", http.StatusSeeOther)
			return
		}
		p.errou(ip)
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.WriteHeader(http.StatusUnauthorized)
		fmt.Fprintf(w, paginaEntrar, "Palavra-chave errada. / Wrong keyword. / Palabra clave incorrecta.")
		return
	}
	if p.cookieValido(r) {
		p.prox.ServeHTTP(w, r)
		return
	}
	if strings.Contains(r.Header.Get("Accept"), "text/html") {
		w.Header().Set("Content-Type", "text/html; charset=utf-8")
		w.Header().Set("Cache-Control", "no-store")
		w.WriteHeader(http.StatusUnauthorized)
		fmt.Fprintf(w, paginaEntrar, "")
		return
	}
	http.Error(w, "palavra-chave necessária / keyword required", http.StatusUnauthorized)
}

// enderecos lista os IPv4 desta máquina (fora o loopback), para dizer a quem for abrir de outro computador.
func enderecos() []string {
	var out []string
	ifs, err := net.InterfaceAddrs()
	if err != nil {
		return out
	}
	for _, a := range ifs {
		if ipn, ok := a.(*net.IPNet); ok && !ipn.IP.IsLoopback() && ipn.IP.To4() != nil && !ipn.IP.IsLinkLocalUnicast() {
			out = append(out, ipn.IP.String())
		}
	}
	return out
}

func escutar(rede bool, porta int) (net.Listener, error) {
	host := "127.0.0.1"
	if rede {
		host = "0.0.0.0"
	}
	if porta != 0 {
		return net.Listen("tcp", fmt.Sprintf("%s:%d", host, porta))
	}
	for p := 47810; p < 47900; p++ {
		if ln, err := net.Listen("tcp", fmt.Sprintf("%s:%d", host, p)); err == nil {
			return ln, nil
		}
	}
	return net.Listen("tcp", host+":0")
}

func main() {
	porta := flag.Int("porta", 0, "porta (0 = a do servir.json, ou a primeira livre a partir de 47810)")
	semNavegador := flag.Bool("sem-navegador", false, "não abrir o navegador")
	rede := flag.Bool("rede", false, "deixar quem estiver na mesma rede abrir os casos")
	palavra := flag.String("palavra", "", "palavra-chave (sem ela, o acesso é livre)")
	flag.Parse()
	raiz := pasta()
	if _, err := os.Stat(filepath.Join(raiz, "casos", "casos.json")); err != nil {
		fmt.Println("Não achei os casos (casos/casos.json) ao lado deste programa:", raiz)
		fmt.Println("Cases not found next to this program. / No se encontraron los casos junto a este programa.")
		time.Sleep(15 * time.Second)
		os.Exit(1)
	}
	cfg := lerConfig(raiz)
	if *rede {
		cfg.Rede = true
	}
	if *palavra != "" {
		cfg.Sal = fmt.Sprintf("%d", time.Now().UnixNano())
		cfg.PalavraSha256 = hashDaPalavra(cfg.Sal, *palavra)
	}
	pt := *porta
	if pt == 0 {
		pt = cfg.Porta
	}
	ln, err := escutar(cfg.Rede, pt)
	if err != nil {
		fmt.Println("Não deu para abrir:", err)
		time.Sleep(15 * time.Second)
		os.Exit(1)
	}
	pn := ln.Addr().(*net.TCPAddr).Port
	local := fmt.Sprintf("http://127.0.0.1:%d/", pn)
	fmt.Println("Ipê — pacote de casos")
	fmt.Println("Abra no navegador / Open in the browser / Abra en el navegador:", local)
	if cfg.Rede {
		fmt.Println()
		fmt.Println("Na rede (outros computadores) / On the network / En la red:")
		for _, ip := range enderecos() {
			fmt.Printf("    http://%s:%d/\n", ip, pn)
		}
		if cfg.PalavraSha256 != "" {
			fmt.Println("Peça a palavra-chave a quem montou os casos. / Keyword required. / Se pide la palabra clave.")
		} else {
			fmt.Println("Acesso livre, sem senha. / Open access, no password. / Acceso libre, sin contraseña.")
		}
		fmt.Println("Se o Windows perguntar sobre o firewall, permita (rede privada). / If Windows asks about the firewall, allow it (private network).")
	}
	fmt.Println()
	fmt.Println("Deixe esta janela aberta enquanto estiver vendo os casos; feche-a para terminar.")
	fmt.Println("Keep this window open while viewing; close it to finish. / Deje esta ventana abierta; ciérrela para terminar.")
	if !*semNavegador {
		go func() {
			time.Sleep(400 * time.Millisecond)
			if err := abrir(local); err != nil {
				fmt.Println("(não abri o navegador sozinho:", err, ")")
			}
		}()
	}
	var h http.Handler = semCache{http.FileServer(http.Dir(raiz))}
	if cfg.PalavraSha256 != "" {
		seg := make([]byte, 32)
		_, _ = rand.Read(seg)
		h = &porteiro{prox: h, sal: cfg.Sal, hash: cfg.PalavraSha256, segredo: seg, erros: map[string][]time.Time{}}
	}
	srv := &http.Server{Handler: h, ReadHeaderTimeout: 10 * time.Second}
	if err := srv.Serve(ln); err != nil {
		fmt.Println(err)
		time.Sleep(15 * time.Second)
	}
}
