-- Private shop branding photographs are normalized to WebP by the backend.
update storage.buckets
set allowed_mime_types = array_append(allowed_mime_types, 'image/webp')
where id='jewel-studio-private' and public=false and allowed_mime_types is not null
  and not ('image/webp'=any(allowed_mime_types));
