import base64
import io
from datetime import timedelta
from uuid import UUID, uuid4

import pytest
from pypdf import PdfWriter
from test_object_storage import start
from test_requests import NOW, command

from choreograph import guest_pdf_files, jobs, knowledge
from choreograph.errors import DomainError
from choreograph.models import DocumentVersion, Manifest
from choreograph.parse_document import MAX_TEXT_FILE_BYTES
from choreograph.persistence import Session, repo_rows

pytestmark=pytest.mark.parametrize('database',['objects'],indirect=True)


def upload(client, headers, state, data, key=None, *, filename='Guest Guide.pdf'):
    return command(client,headers,state,{'kind':'pdf','filename':filename,'data':base64.b64encode(data).decode()},
                   '/v1/documents',key,method='post')


def private_ids(state):
    return {UUID(row['id']) for row in state['documents'] if row['private']}


def source_path(version_id):
    return f'/v1/documents/{version_id}/source'


@pytest.mark.parametrize('end',['reset','expiry'])
def test_private_pdf_read_replay_addition_and_retirement(database, end):
    engine,_=database
    clock=[NOW]
    client,headers,state=start(database,lambda:clock[0])
    data=(knowledge.PACK/'preparation-guide-v2.pdf').read_bytes()
    with client:
        key=str(uuid4())
        first=upload(client,headers,state,data,key)
        assert first.status_code==200,first.text
        ready=first.json()['state'];[version]=private_ids(ready)
        replay=upload(client,headers,state,data,key).json()
        assert replay['replayed'] and private_ids(replay['state'])=={version}
        records,_=engine.load()
        stored=next(row for row in records['document_versions'] if row['id']==version)
        assert stored['source']==b''
        with Session(engine) as db:
            file=db.get(guest_pdf_files.GuestPDFFile,version)
            assert file.delete_after is None and not file.purging
            name=file.object_key
        encrypted,_=engine.objects.read(name)
        assert encrypted!=data and engine.cipher.decrypt(encrypted)==data
        response=client.get(source_path(version),headers=headers)
        assert response.content==data and response.headers['cache-control']=='no-store'
        stranger,stranger_headers,_=start(database,lambda:clock[0])
        with stranger:
            assert stranger.get(source_path(version),headers=stranger_headers).status_code==404

        second_data=(knowledge.PACK/'service-guide.pdf').read_bytes()
        second=upload(client,headers,ready,second_data,filename='Guest Service Notes.pdf')
        assert second.status_code==200,second.text
        added=second.json()['state'];[second_version]=private_ids(added)-{version}
        assert len(added['documents'])==8 and added['uploads_left']==2
        assert client.get(source_path(version),headers=headers).content==data
        jobs.maintenance(engine,clock[0])
        assert engine.objects.read(name)[0]==encrypted
        assert client.get(source_path(second_version),headers=headers).content==second_data
        with Session(engine) as db:second_key=db.get(guest_pdf_files.GuestPDFFile,second_version).object_key

        if end=='reset':
            response=client.post('/v1/reset',headers=headers,
                json={'generation':added['generation'],'timezone':added['timezone']})
            assert response.status_code==200,response.text
        else:
            clock[0]+=timedelta(hours=3)
        jobs.maintenance(engine,clock[0])
        for identifier, key_name in ((version,name),(second_version,second_key)):
            assert client.get(source_path(identifier),headers=headers).status_code in {404,410}
            assert engine.objects.read(key_name)==(None,'0')
        with Session(engine) as db:assert not repo_rows(db,guest_pdf_files.GuestPDFFile)


def test_unknown_blob_write_preserves_manifest_and_is_swept(database,monkeypatch):
    engine,_=database
    client,headers,state=start(database)
    replace=engine.objects.replace

    def uncertain(name,data,generation):
        result=replace(name,data,generation)
        if name.startswith('guest-pdfs/') and generation!='0':
            raise DomainError('STORAGE_UNAVAILABLE','Uncertain test acknowledgement.',503)
        return result

    monkeypatch.setattr(engine.objects,'replace',uncertain)
    with client:
        source=(knowledge.PACK/'preparation-guide-v2.pdf').read_bytes()
        result=upload(client,headers,state,source)
        assert result.status_code==503
        assert client.get('/v1/session',headers=headers).json()['documents']==state['documents']
        with Session(engine) as db:
            [file]=repo_rows(db,guest_pdf_files.GuestPDFFile)
            assert file.delete_after is not None and db.get(DocumentVersion,file.id) is None
        assert engine.cipher.decrypt(engine.objects.read(file.object_key)[0])==source
        jobs.maintenance(engine,NOW+timedelta(minutes=6))
        with Session(engine) as db:assert not repo_rows(db,guest_pdf_files.GuestPDFFile)
        assert engine.objects.read(file.object_key)==(None,'0')


def test_late_uploader_cannot_recreate_swept_original(database):
    engine,_=database
    file=guest_pdf_files.GuestPDFFile(id=uuid4(),workspace_id=uuid4(),generation=1,
                                     delete_after=NOW,purging=False)
    with Session(engine) as db,db.begin():db.add(file)
    reservation=engine.objects.replace(file.object_key,b'','0')
    jobs.maintenance(engine,NOW)
    assert engine.objects.read(file.object_key)==(None,'0')
    with pytest.raises(DomainError,match='WRITE_RETRY'):
        engine.objects.replace(file.object_key,b'late original',reservation)
    with Session(engine) as db:assert db.get(guest_pdf_files.GuestPDFFile,file.id) is None


def test_late_reservation_after_marker_cleanup_is_discarded(database,monkeypatch):
    engine,_=database
    client,headers,state=start(database)
    acquire=engine.acquire
    replace=engine.objects.replace
    workspace_lease=[]
    late=[]

    def capture(name,**kwargs):
        lease=acquire(name,**kwargs)
        if lease is not None and name.startswith('workspace-'):workspace_lease.append(lease)
        return lease

    def resume_after_cleanup(name,data,generation):
        if name.startswith('guest-pdfs/'):
            assert data==b'' and generation=='0'
            engine.release(workspace_lease[-1])
            jobs.maintenance(engine,NOW+timedelta(minutes=6))
            late.append(name)
        return replace(name,data,generation)

    monkeypatch.setattr(engine,'acquire',capture)
    monkeypatch.setattr(engine.objects,'replace',resume_after_cleanup)
    with client:
        source=(knowledge.PACK/'preparation-guide-v2.pdf').read_bytes()
        result=upload(client,headers,state,source)
        assert result.status_code==409
        assert client.get('/v1/session',headers=headers).json()['documents']==state['documents']
        [name]=late
        assert engine.objects.read(name)==(None,'0')
        with Session(engine) as db:assert not repo_rows(db,guest_pdf_files.GuestPDFFile)


def test_unknown_manifest_commit_preserves_published_original(database,monkeypatch):
    engine,_=database
    client,headers,state=start(database)
    save=engine.save
    unknown=[]

    def uncertain(records,generation):
        result=save(records,generation)
        if not unknown and any(file['delete_after'] is None for file in records.get('guest_pdf_files',[])):
            unknown.append(True)
            raise DomainError('STORAGE_UNAVAILABLE','Uncertain test acknowledgement.',503)
        return result

    monkeypatch.setattr(engine,'save',uncertain)
    with client:
        source=(knowledge.PACK/'preparation-guide-v2.pdf').read_bytes()
        key=str(uuid4())
        result=upload(client,headers,state,source,key)
        assert result.status_code==503
        jobs.maintenance(engine,NOW+timedelta(minutes=6))
        replay=upload(client,headers,state,source,key).json()
        assert replay['replayed']
        [version]=private_ids(replay['state'])
        assert client.get(source_path(version),headers=headers).content==source


def test_unknown_removal_is_reconciled_on_next_due_sweep(database,monkeypatch):
    engine,_=database
    file=guest_pdf_files.GuestPDFFile(id=uuid4(),workspace_id=uuid4(),generation=1,
                                     delete_after=NOW,purging=False)
    with Session(engine) as db,db.begin():db.add(file)
    engine.objects.replace(file.object_key,engine.cipher.encrypt(b'private PDF'), '0')
    delete=engine.objects.delete

    def uncertain(*args):
        delete(*args)
        raise DomainError('STORAGE_UNAVAILABLE','Uncertain test acknowledgement.',503)

    with monkeypatch.context() as patch:
        patch.setattr(engine.objects,'delete',uncertain)
        jobs.maintenance(engine,NOW)
        with Session(engine) as db:assert db.get(guest_pdf_files.GuestPDFFile,file.id).purging
    assert engine.objects.read(file.object_key)==(None,'0')
    jobs.maintenance(engine,NOW+timedelta(minutes=1))
    with Session(engine) as db:assert db.get(guest_pdf_files.GuestPDFFile,file.id) is None


def test_legacy_embedded_pdf_reads_alongside_the_restored_canonical_and_new_upload(database):
    engine,_=database
    client,headers,state=start(database)
    writer=PdfWriter(clone_from=knowledge.PACK/'preparation-guide-v2.pdf')
    writer.add_metadata({'/FixtureNote': 'x'*MAX_TEXT_FILE_BYTES})
    output=io.BytesIO()
    writer.write(output)
    original=output.getvalue()
    assert len(original)>MAX_TEXT_FILE_BYTES
    with Session(engine) as db,db.begin():
        workspace_id=UUID(state['workspace_id'])
        parsed=knowledge.parse_version(original,'pdf','preparation','Preparation Guide','Guest 1',
                                       NOW,owner=workspace_id)
        row,chunks=knowledge.embed_version(parsed)
        db.add(row);db.add_all(chunks)
        db.get(Manifest,(workspace_id,'preparation')).version_id=row.id
    with client:
        restored=client.get('/v1/session',headers=headers).json()
        assert private_ids(restored)=={row.id}
        assert [doc for doc in restored['documents'] if not doc['private']]==state['documents']
        assert client.get(source_path(row.id),headers=headers).content==original
        result=upload(client,headers,restored,(knowledge.PACK/'service-guide.pdf').read_bytes())
        assert result.status_code==200,result.text
        [second]=private_ids(result.json()['state'])-{row.id}
        assert client.get(source_path(row.id),headers=headers).content==original
        with Session(engine) as db:
            assert db.get(DocumentVersion,row.id) is not None
            assert [file.id for file in repo_rows(db,guest_pdf_files.GuestPDFFile)]==[second]
