<?php
// Picks for the footage library: anyone may read them; only the holder of the key may save.
// GET  picks.php            -> {"projects": ["album01", ...]}
// GET  picks.php?p=album01  -> {"choice": [...], "notes": "..."}
// POST picks.php?p=album01  with header X-Key and body {"choice": [...], "notes": "..."}
// The key's SHA-256 lives in data/key.php (not in the repo); data/ is closed to the web by its .htaccess.
header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');

$dir = __DIR__ . '/data';
$p = preg_replace('/[^a-z0-9-]/', '', strtolower($_GET['p'] ?? ''));
$p = substr($p, 0, 40);

function fail($code, $msg) { http_response_code($code); echo json_encode(['error' => $msg]); exit; }

if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    if ($p === '') {
        $names = [];
        foreach (glob($dir . '/picks-*.json') ?: [] as $f) { $names[] = substr(basename($f, '.json'), 6); }
        sort($names);
        echo json_encode(['projects' => $names]);
        exit;
    }
    $f = "$dir/picks-$p.json";
    echo is_file($f) ? file_get_contents($f) : json_encode(['choice' => [], 'notes' => '']);
    exit;
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') fail(405, 'GET or POST only');
if ($p === '') fail(400, 'no project');
@include $dir . '/key.php';
if (!defined('FOOTAGE_KEY_SHA256')) fail(500, 'not set up');
if (!hash_equals(FOOTAGE_KEY_SHA256, hash('sha256', $_SERVER['HTTP_X_KEY'] ?? ''))) fail(403, 'wrong key');

$raw = file_get_contents('php://input', false, null, 0, 200000);
$in = json_decode($raw, true);
if (!is_array($in) || !is_array($in['choice'] ?? null)) fail(400, 'bad body');
$choice = [];
foreach (array_slice($in['choice'], 0, 3000) as $id) {
    if (is_string($id) && $id !== '' && strlen($id) <= 200) $choice[] = $id;
}
$notes = is_string($in['notes'] ?? null) ? substr($in['notes'], 0, 10000) : '';
$out = json_encode(['choice' => array_values(array_unique($choice)), 'notes' => $notes, 'saved' => gmdate('c')],
                   JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE);
$tmp = "$dir/.picks-$p." . bin2hex(random_bytes(4));
if (file_put_contents($tmp, $out) === false || !rename($tmp, "$dir/picks-$p.json")) fail(500, 'could not save');
echo $out;
