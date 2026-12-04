"""Export only attached published-property image aliases for static snapshots."""
def export_property_images(cms,props,output):
    with cms.app.test_client() as client:
        for prop in props:
            for photo in prop['photos']:
                path=cms.public_photo_url(prop,photo)
                response=client.get(path)
                if response.status_code!=200:raise RuntimeError('Cannot export property image.')
                target=output/path.lstrip('/');target.parent.mkdir(parents=True,exist_ok=True)
                target.write_bytes(response.data);response.close()
